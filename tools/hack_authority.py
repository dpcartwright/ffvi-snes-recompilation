#!/usr/bin/env python3
"""Phase 4: derive a first-pass disassembly authority for the SNES Advance hack from vanilla.

  hack_authority.py <vanilla-authority.json> <hack.sfc> <out.json> [--context 2]

The hack has no source. Its first 3 MiB are the vanilla ROM with edits, and new code and data
live in $F0-$FF. This carries over every vanilla instruction whose bytes, and the bytes of
`--context` neighbouring instructions on each side, are unchanged at the same address in the hack.
The context requirement drops instructions next to an edit, where a patched hook may have changed
the control flow. Vanilla data regions are kept only where every byte is unchanged. Everything else
(edited code, banks $F0+) is left for the analyzer to discover from roots, as unknown evidence.
Dispatch tables are not carried over; re-derive them with tools/add_dispatches.py on the hack ROM.
"""
import argparse
import hashlib
import json


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("authority")
    ap.add_argument("hack_rom")
    ap.add_argument("out")
    ap.add_argument("--context", type=int, default=2)
    a = ap.parse_args()
    van = json.load(open(a.authority))
    rom = open(a.hack_rom, "rb").read()
    if len(rom) % 0x8000 == 512:
        rom = rom[512:]

    insns = sorted(van["instructions"], key=lambda i: int(i["pc24"], 16))
    same = []
    for i in insns:
        pc = int(i["pc24"], 16)
        b = bytes.fromhex(i["bytes"])
        off = pc - 0xC00000
        same.append(rom[off:off + len(b)] == b)
    kept = []
    for n, i in enumerate(insns):
        lo, hi = max(0, n - a.context), min(len(insns), n + a.context + 1)
        if all(same[lo:hi]):
            kept.append({"pc24": i["pc24"], "bytes": i["bytes"], "source": i.get("source", "")})
    vrom_bytes = {}
    data = []
    for r in van["data_regions"]:
        s, e = int(r["start_pc24"], 16), int(r["end_pc24"], 16)
        # a vanilla data region is trusted only where its bytes are unchanged; split around edits
        run = None
        for pc in range(s, e):
            off = pc - 0xC00000
            ok = off < len(rom) and van_byte(vrom_bytes, van, pc) == rom[off]
            if ok and run is None:
                run = pc
            elif not ok and run is not None:
                data.append((run, pc)); run = None
        if run is not None:
            data.append((run, e))
    out = {
        "schema": "snesrecomp disassembly authority v1",
        "rom_sha256": hashlib.sha256(rom).hexdigest(),
        "instructions": kept,
        "data_regions": [{"start_pc24": f"0x{s:06X}", "end_pc24": f"0x{e:06X}"} for s, e in data],
        "unknown_source_spans": [],
        "provenance": dict(van.get("provenance", {}), derived_from="vanilla authority via tools/hack_authority.py",
                           context=a.context),
    }
    json.dump(out, open(a.out, "w"), indent=1)
    print(f"carried {len(kept)}/{len(insns)} instructions ({100 * len(kept) / len(insns):.1f}%), "
          f"{len(data)} data regions; banks $F0+ left for discovery")


def van_byte(cache, van, pc):
    """Byte of the vanilla ROM at pc, reconstructed lazily from the authority's ROM path."""
    rom = cache.get("rom")
    if rom is None:
        path = van.get("_vanilla_rom_path") or "vanilla/ff3_us_v1.1.sfc"
        rom = cache["rom"] = open(path, "rb").read()
    return rom[pc - 0xC00000]


if __name__ == "__main__":
    main()
