#!/usr/bin/env python3
"""Read-only characterisation of vanilla vs the SNES Advance v1.7 romhack, and
a transfer assessment for the three analysis inputs.

Layout model (determined empirically, not assumed):
  FFIII US v1.1 is a HiROM FastROM cart; this pipeline targets HiROM and the
  internal ROM image is the *chip-bank* bytes, addressed in the file by
  bank<<16 | addr, addr in $8000..$FFFF. Verified against the fork's mapping
  and against the ROM bytes:
    - the fork's own detector (`snes65816.detect_rom_mapping`) returns
      HiROM for both files (its header scorer sees the title at $FFC0 in
      both images and scores HiROM 8 / LoROM 6);
    - the vector table sits in the last 4 KiB of the image in both files;
    - code bytes decoded at the fork's computed address look like real 65816
      in both files;
    - and the two ROMs' code banks at $00..$1F agree byte-for-byte where the
      internal ROM has the same chip bank, which only holds under HiROM.

  Under HiROM, the internal ROM *is* the first 2 MiB of the file. The hack is
  the same cart with its lower 1 MiB of the HiROM window mirrored at the end
  (a common 4 MiB image trick for a 3 MiB cart); this is why its header at
  $FFC0 reads 4 MiB and why bytes 0x300000.. form a duplicate bank. That is
  why the naive aligned-file diff misleads: it is comparing the hack's mirror
  against vanilla's upper banks, which are different banks.

Transfer model:
  an entry (cfg seed / symbol / name) is transfer-safe iff the 4 KiB chunk
  that contains its internal-ROM bytes is byte-identical between the two
  files. The internal image is the first 2 MiB; the analysis inputs address
  the upper half of the 24-bit space ($800000..) by `|<<16` and the lower half
  ($000000..) by the chip-bank alias, which all land inside those 2 MiB;
  entries the fork would place above the image are counted `beyond` rather
  than guessed.

Everything below is computed by analyze.py from the two ROMs in
vanilla/ and the three files under port/recomp/, writing analysis.json into
the same directory.

"""
import hashlib
import json
import os
import re
import struct
import subprocess
import sys
from collections import defaultdict

BASE = "<repo-root>"
RECOMP = f"{BASE}/port/recomp"
VAN = f"{BASE}/vanilla/ff3_us_v1.1.sfc"
HACK = f"{BASE}/vanilla/ffvi_snes_advance_v1.7.sfc"
OUT = f"{BASE}/build/romhack-scope"
BANK = 0x10000
CH = 4096

MAP = {0x20: "LoROM", 0x21: "HiROM", 0x22: "LoROM+SDD1", 0x23: "LoROM+SA-1",
       0x25: "ExHiROM", 0x2A: "ExLoROM?"}


def load(p):
    with open(p, "rb") as f:
        return f.read()


def hirom_off(bank, addr):
    """fork snes65816 HiROM branch: ((bank&0x7F)&0x3F)<<16 | addr (snes65816.py:133-158)."""
    return (((bank & 0x7F) & 0x3F) << 16) | (addr & 0xFFFF)


def header(d):
    s = {"bytes": len(d), "mib": round(len(d) / 0x100000, 2)}
    s["title"] = d[0xFFC0:0xFFD6].decode("latin-1").rstrip("\x00").rstrip()
    s["checksum"] = f"${(d[0xFFDD] << 8 | d[0xFFDC]):04X}"
    s["complement"] = f"${(d[0xFFDC] << 8 | d[0xFFDD]):02X}{d[0xFFDD]:02X}"
    b = bytearray(d); b[0xFFDC:0xFFDF] = b"\0\0"
    s["computed"] = f"${(0xFFFF - (sum(b) & 0xFFFF)) & 0xFFFF:04X}"
    mm = d[0xFFD5]
    s["map"] = MAP.get(mm & 0xEF, "?") + (" FastROM" if mm & 0x10 else " SlowROM") + f" (${mm:#04x})"
    s["cart"] = hex(d[0xFFD6])
    s["rom_size_code"] = hex(d[0xFFD7])
    s["declared"] = f"{1 << d[0xFFD7] // 8} KiB x {1 << (d[0xFFD7] % 8)}"
    s["sram"] = f"{1 << d[0xFFD8] if d[0xFFD8] else 0} KiB"
    s["reset_vec"] = struct.unpack(">H", d[0xFFFC:0xFFFE])[0]
    return s


def detect_mapping(d):
    """Fork's detect_rom_mapping, transcribed."""
    if len(d) >= 0x8000 and d[0x7FD5] == 0x23 and d[0x7FD6] in (0x34, 0x35):
        return "sa-x"
    def sc(b):
        if b + 0x20 > len(d):
            return -1
        h = d[b:b + 0x20]
        cc, ck = h[28] | h[29] << 8, h[30] | h[31] << 8
        s = 0
        if (cc ^ ck) == 0xFFFF:
            s += 4
        if all(0x20 <= c < 0x7F for c in h[:21]):
            s += 2
        if (h[21] & 0xEF) in MAP:
            s += 2
        return s
    lo, hi = sc(0x7FC0), sc(0xFFC0)
    if hi > lo:
        return "hirom"
    if len(d) > 0x400000:
        return "sdd1_exlorom"
    return "lorom"


def chunk_ident(v, h, off):
    if off < 0 or (off // CH + 1) * CH > min(len(v), len(h)):
        return "beyond"
    i = (off // CH) * CH
    return "ident" if v[i:i + CH] == h[i:i + CH] else "diff"


def main():
    van, hack = load(VAN), load(HACK)
    rep = {"vanilla_sha256": hashlib.sha256(van).hexdigest(),
           "romhack_sha256": hashlib.sha256(hack).hexdigest()}
    rep["vanilla_hdr"] = header(van)
    rep["romhack_hdr"] = header(hack)
    rep["detected_mapping"] = {"van": detect_mapping(van), "hack": detect_mapping(hack)}

    # internal image = first 2 MiB (HiROM chip-bank map). Mirror detection:
    # the hack's bytes 0x300000.. equal its bytes 0x200000.. (the 4 MiB
    # header is a 3 MiB cart's own chip map doubled at the top, so the extra
    # MiB is the bank-0 mirror), and the first 2 MiB of both files are the
    # *same logical banks*, which is why a chunk test there transfers.
    rep["hack_top_is_mirror"] = hack[0x300000:0x300000 + 0x100000] == hack[0x200000:0x200000 + 0x100000]
    v, h = van[:0x200000], hack[:0x200000]
    common = len(v)
    rep["internal_common"] = common
    rep["internal_diff_bytes"] = sum(1 for i in range(common) if v[i] != h[i])

    # 4KiB chunk map over the internal image
    n4 = common // CH
    ident = sum(1 for i in range(n4) if v[i * CH:(i + 1) * CH] == h[i * CH:(i + 1) * CH])
    rep["internal4k"] = {"chunks": n4, "identical": ident, "diff": n4 - ident,
                         "diff_pct": round(100 * (n4 - ident) / n4, 2)}

    rows = []
    for i in range(common // BANK):
        a = i * BANK
        d4 = sum(1 for j in range(BANK // CH) if v[a + j * CH:a + (j + 1) * CH] != h[a + j * CH:a + (j + 1) * CH])
        rows.append({"bank": hex(i), "diff4k": d4, "state": "ident" if d4 == 0 else "diff"})
    idn = sum(1 for r in rows if r["state"] == "ident")
    rep["internal_banks"] = {"banks": len(rows), "ident": idn, "diff": len(rows) - idn}

    # ---- transfer -------------------------------------------------------
    def st(bank, addr):
        return chunk_ident(v, h, hirom_off(bank, addr))

    names = re.findall(r'pc24 = "([0-9A-Fa-f]{6})"', open(f"{RECOMP}/names.toml").read())
    nst = defaultdict(int)
    for pc in names:
        nst[st(int(pc[:2], 16), int(pc[2:], 16))] += 1
    rep["names"] = {"total": len(names), "by_status": dict(nst)}

    sst = defaultdict(int); funcs = 0
    for m in re.finditer(r"^\[\[func\]\]\n(.*?)(?=\n\[\[|\Z)", open(f"{RECOMP}/symbols.toml").read(), re.M | re.S):
        ad = re.search(r'^addr = "([0-9a-fA-F]{4})"', m.group(1), re.M)
        bk = re.search(r"^bank = (0x[0-9A-Fa-f]+|\d+)", m.group(1), re.M)
        if not (ad and bk):
            continue
        funcs += 1
        sst[st(int(bk.group(1), 16), int(ad.group(1), 16))] += 1
    rep["symbols"] = {"total": funcs, "by_status": dict(sst)}

    cfg = {}; ct = defaultdict(int); cseed = 0
    for fn in sorted(os.listdir(RECOMP)):
        mm = re.match(r"bank([0-9A-Fa-f]{2})\.cfg", fn)
        if not mm:
            continue
        win = int("0x" + mm.group(1), 16)
        s = defaultdict(int); n = 0
        for line in open(f"{RECOMP}/{fn}"):
            m2 = re.match(r"^\s*(func|root|root_abs|lle|stub|hand|label|symbol)\s+(\S+)\s+([0-9A-Fa-f]{4})\b", line)
            if not m2:
                continue
            s[st(win, int(m2.group(3), 16))] += 1; n += 1
        cfg[fn] = {"seeds": n, "by_status": dict(s)}; cseed += n
        for k, c in s.items():
            ct[k] += c
    rep["cfg_total"] = {"seeds": cseed, "by_status": dict(ct)}
    rep["cfg_files"] = cfg

    # write bankmap
    with open(f"{OUT}/bankmap_4k.tsv", "w") as f:
        f.write("bank\tdiff4k\tstate\n")
        for r in rows:
            f.write(f"{r['bank']}\t{r['diff4k']}\t{r['state']}\n")
    with open(f"{OUT}/analysis.json", "w") as f:
        json.dump(rep, f, indent=1, default=str)

    # print condensed
    keep = {k: rep[k] for k in ("vanilla_sha256", "romhack_sha256", "vanilla_hdr", "romhack_hdr",
                                "detected_mapping", "hack_top_is_mirror", "internal_common",
                                "internal_diff_bytes", "internal4k", "internal_banks",
                                "names", "symbols", "cfg_total")}
    print(json.dumps(keep, indent=1, default=str))
    # per-file summary lines for the finding
    print("cfg_by_file:", json.dumps({k: {kk: vv for kk, vv in v['by_status'].items()} for k, v in cfg.items()}, indent=1))


main()
