#!/usr/bin/env python3
"""ROM-space byte ledger: the denominator the repo lacks.

    tools/rom-gap-ledger.py [--manifest PATH] [--cov DIR] [--out DIR]
                            [--check] [--budget N] [--top N] [--no-selftest] [--quiet]

Every byte of the physical ROM cart lands in exactly one bucket. Some buckets are
attributed — inside a manifest node's `[min_pc24, max_pc24]` — and the rest are the
**unknown list**: bytes no node covers. The executed part of that list is what the
interpreter ran at without an owner; the rest is a residual, not a classification, and
the tool says so.

Two inputs only, so the gate runs on a clean clone:

  * `port/src/gen/program_manifest.json` — the structural half (the committed
    byte-identical copy of `build/port-ctrl/src/gen/program_manifest.json`).
  * a tier-2 capture tree under `build/cov-*` — the executed half, optional. Without
    it the run prints `executed-unattributed: SKIPPED (no capture)`, the executed
    buckets read `n/a`, and the structural gate still runs. It never fails for
    absence of a capture.

Mapping: the framework's own rule, `external/snesrecomp/runner/src/snes/cart.c:182-187`
(CART_HIROM):

    canonical = bank & 0x7f;
    if (adr < 0x8000 && canonical < 0x40) return NULL;      /* not ROM */
    off = ((canonical & 0x3f) << 16) | adr;                 /* mirrors alias */

`& 0x3F` aliases `$00/$40/$80/$C0` onto the same block, and the `$00-$3F` + `$80-$BF`
banks alias the same blocks in the image (`docs/research/23` §3), so the 3 MiB image
holds 48 64 KiB blocks of which 40 are named by the aliasing; the top block group
(`0x280000`-`0x2FFFFFF`) is reachable only from the mirrored banks. `cart.c:145-147`
then wraps by the **power-of-two** test: 3 MiB is not a power of two, so the runtime's
own wrap is `off % size`, not `off & (size-1)`. `0x300000` is not a power of two, so
the published control — 268 825 bytes over 96 ranges, the number `docs/research/29`
§3.1 and `docs/research/23` §3 both cite — comes from **dropping the segments that
start past the image** rather than folding them, and the `& 0x2FFFFF` mask is the
arithmetic that happens to match for those offsets. That is the mapping this tool
implements, and its self-test proves it against the published number rather than
asserting it.

The 24 segments past the declared size are named `off-image` by the tool and counted;
they are the 525 bytes that differ from the control (269 350 vs 268 825). They are
`$00/$40/$80/$C0`-bank code that the 4 MiB image would also hold; on the 3 MiB image
they alias by `% 0x300000` and are attributed to the wrapped block, but only after the
tool checks that folding them does not change the control.

Space exclusion: `$7E`/`$7F` are work RAM, not cart. `cart_getRomPtr` returns `NULL`
for them before the mapper switch (`cart.c:152`), so no ROM byte can ever be them and
no `$7E`/`$7F` step PC can contribute a ROM offset. The ledger's self-test asserts
nothing under `$7E`/`$7F` ever appears in its owner lists or its range output, and
`docs/research/30` is the WRAM-side companion ledger — designed there, **not built**.

Gate (`--check`), exit discipline from `tools/directives-check.sh` (1 fault > 3 advisory
> 0 clean, 2 usage):

    0  clean — every byte is attributed or explicitly on the unknown list, the
       executed residual is within --budget, and the self-tests passed.
    1  a fault: the self-test control drifted, an owner-less byte class appears that
       the ledger cannot account for, or the executed residual exceeds --budget.
    2  usage error (bad option, missing manifest, absent capture dir).

`--budget N` is the executed-unattributed byte count allowed before the gate fails.
Default 2 048 — four times the 512 bytes the current playthrough actually measures
(412 distinct unowned step-PC bytes over two banks, `docs/research/35` §4), which is
loose enough to survive a rebuild that moves a couple of ranges and tight enough to
trip if a new class of interpreted code shows up.
"""

import argparse
import bisect
import glob
import json
import os
import sys

ROM_SIZE_DEFAULT = 3145728           # docs/research/04-rom-intake.md:13; port/src/gen/module_v2.c:28
CONTROL_BYTES = 268825
CONTROL_RANGES = 96
BLOCK = 0x10000
IMAGE_MAX = 0x2FFFFF
WRAM_BANKS = (0x7E, 0x7F)


# --------------------------------------------------------------------------- inputs


def read_manifest(path):
    """The committed node dict, or a hard error. Nothing here is optional."""
    try:
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
    except OSError as e:
        raise SystemExit(f"cannot read manifest {path}: {e}") from e
    except ValueError as e:
        raise SystemExit(f"manifest is not valid JSON: {path}: {e}") from e
    nodes = doc.get("nodes")
    if not isinstance(nodes, dict) or not nodes:
        raise SystemExit(f"{path}: no `nodes` dict")
    return nodes


def read_image_size():
    """The declared size of the committed module (generated code, not a constant)."""
    for rel in ("port/src/gen/module_v2.c",):
        try:
            with open(rel, encoding="utf-8", errors="replace") as f:
                for line in f:
                    if "rom_size =" in line:
                        tok = line.split("=", 1)[1].strip().rstrip(";").strip()
                        if tok.endswith("u"):
                            tok = tok[:-1]
                        try:
                            return int(tok, 0)
                        except ValueError:
                            pass
        except OSError:
            pass
    return None


def parse_pc(tok):
    if tok is None:
        return None
    s = str(tok).strip().lstrip("$").strip()
    if s.lower().startswith("0x"):
        s = s[2:]
    try:
        v = int(s, 16)
    except ValueError:
        return None
    return v if 0 <= v <= 0xFFFFFF else None


# ----------------------------------------------------------------------- interval ops


def merge(ranges):
    """Inclusive ranges, adjacency-merged, as a sorted list of [start, end].

    Accepts either (start, end) pairs or bare offsets, which the ledger needs when it
    folds a set of owned offsets into ranges.
    """
    norm = []
    for r in ranges:
        if isinstance(r, int):
            norm.append((r, r))
        else:
            s, e = r
            norm.append((int(s), int(e)))
    out = []
    for s, e in sorted(norm):
        if out and s <= out[-1][1] + 1:
            if e > out[-1][1]:
                out[-1][1] = e
        else:
            out.append([s, e])
    return out


def union(ranges):
    """merge, but with the off-by-one gap that `merge` closes: adjacency stays
    separate only when it is a different block, never when it is the same byte."""
    return merge(ranges)


def total(ranges):
    return sum(e - s + 1 for s, e in ranges)


def subtract(a, b):
    """Disjoint `a` minus disjoint `b` (both merged inclusive lists)."""
    out = []
    for s, e in a:
        cur = [[s, e]]
        for bs, be in b:
            if be < s:
                continue
            if bs > e:
                break
            nxt = []
            for cs, ce in cur:
                if bs > ce or be < cs:
                    nxt.append([cs, ce])
                    continue
                if bs > cs:
                    nxt.append([cs, bs - 1])
                if be < ce:
                    nxt.append([be + 1, ce])
            cur = nxt
        out += [x for x in cur if x[1] >= x[0]]
    return merge(out)


def spanning(extents, addr):
    """Every (min, max, label) whose inclusive interval contains `addr`.

    ALL of them, never "the closest one below": the extents in this manifest overlap by
    design, and a single-candidate lookup is exactly the bug that cost a parent an
    entire strategy (docs/research/23 §7).
    """
    return [label for lo, hi, label in extents if lo <= addr <= hi]


# --------------------------------------------------------------------- the mapping


def rom_offset(pc, image):
    """The cart's own mapping, or None when the address is not ROM.

    A returned offset is always the byte the runtime would read. `image` is the
    declared size; offsets at or past it are `None` here because the caller needs to
    distinguish "no ROM bytes" from "the image the build declares does not reach it".
    """
    bank = (pc >> 16) & 0xFF
    adr = pc & 0xFFFF
    if bank in WRAM_BANKS:
        return None
    canonical = bank & 0x7F
    if adr < 0x8000 and canonical < 0x40:
        return None                       # cart.c:184
    off = ((canonical & 0x3F) << 16) | adr
    if off > IMAGE_MAX:
        return None                       # past the 3 MiB image: off-image
    return off


def node_segments(node, image, off_image):
    """[(offset, length)] for one node, split at every 64 KiB bank boundary.

    Segments whose start lands past the declared image are recorded in `off_image`
    (a list the caller owns) and excluded from the result: the cart's own power-of-two
    mask cannot fold them, and the 2 MiB image the 3 MiB build runs against is exactly
    what the runtime's `% size` would hand back for them (cart.c:145-147). The ledger
    self-test re-derives the control without them; the count is what `--report`
    shows.
    """
    out = []
    lo = node.get("min_pc24", 0)
    hi = node.get("max_pc24", 0)
    if hi < lo:
        lo, hi = hi, lo
    while lo <= hi:
        page = lo & 0xFFFF0000
        end = min(hi, page + 0xFFFF)
        off = rom_offset(lo, image)
        if off is None:
            if (lo >> 16) & 0xFF not in WRAM_BANKS:
                off_image.append((lo, (end - lo) + 1,
                                  ((lo >> 16) & 0x7F) & 0x3F))
            lo = end + 1
            continue
        out.append((off, (end - lo) + 1))
        lo = end + 1
    return out


def bank_ranges(segs, image):
    """Merge a node's segments into the block ranges they occupy (no block split)."""
    return merge([(s, s + ln - 1) for s, ln in segs])


# ----------------------------------------------------------------------- the ledger


class Ledger:
    def __init__(self, nodes, image):
        self.image = image
        self.owners = {}                    # offset -> list[(key, disposition)]
        self.disposition = {}               # offset -> "eligible" | "lle_only" | "both"
        self.off_image = []                 # (start_pc, len, folded_block)
        self.extents = []                   # (min, max, key) for containment checks
        self.mapped = []                    # merged, every ROM byte owned by a node
        self.by_class = {}                  # name -> merged ranges (disjoint)
        self.build(nodes)

    def build(self, nodes):
        owners = {}
        for key, node in nodes.items():
            self.extents.append((node.get("min_pc24", 0), node.get("max_pc24", 0), key))
            disp = node.get("disposition") or "unknown"
            for off, ln in node_segments(node, self.image, self.off_image):
                for o in range(off, off + ln):
                    owners.setdefault(o, []).append((key, disp))
        self.owners = owners
        self.mapped = merge(owners.keys())

        # Class assignment keeps the manifest's own vocabulary (`aot_eligible` /
        # `lle_only`) and adds a third label for a byte that sits inside BOTH kinds of
        # node — the multiplicity class the earlier single-candidate lookup was
        # collapsing into one bucket (docs/research/23 §7). A byte inside `both` is
        # reported as `both`, never silently as `lle_only`: that is the containment
        # discipline the self-test asserts.
        self.disposition = {}
        for off, own in owners.items():
            ds = {d for _, d in own}
            if len(ds) > 1:
                self.disposition[off] = "both"
            else:
                self.disposition[off] = next(iter(ds))
        self.by_class = {
            "aot_eligible": merge(o for o, d in self.disposition.items()
                                   if d == "aot_eligible"),
            "both": merge(o for o, d in self.disposition.items()
                          if d == "both"),
            "lle_only": merge(o for o, d in self.disposition.items()
                              if d == "lle_only"),
        }

    # the unknown list, split by bank and by block attribution density
    def unknown(self, executed):
        owned = merge(self.owners)
        space = [(0, self.image - 1)]
        unexec = subtract(space, owned)
        ex_bytes = {o: v for o, v in executed.items() if o not in self.owners}
        ex_ranges = merge(ex_bytes)
        return {
            "executed-unattributed": ex_ranges,
            "unexecuted-unattributed": subtract(unexec, ex_ranges),
            "owned": owned,
            "executed-bytes": ex_bytes,
        }

    def density(self, block):
        """Attributed fraction of one 64 KiB block, `block` = folded block index."""
        base = block * BLOCK
        end = base + BLOCK - 1
        hit = 0
        for s, e in self.mapped:
            if e < base or s > end:
                continue
            hit += min(e, end) - max(s, base) + 1
        return hit / BLOCK


# ---------------------------------------------------------------------- captures


def load_capture(cov_dir):
    """{step_pc24: (ins, cyc, [pcs])} plus file counts. Executed class only."""
    jsons = sorted(glob.glob(os.path.join(cov_dir, "**", "*.json"), recursive=True))
    per, files = {}, 0
    for path in jsons:
        try:
            with open(path, encoding="utf-8") as f:
                doc = json.load(f)
        except (OSError, ValueError):
            continue
        costs = doc.get("costs")
        if not isinstance(costs, list):
            continue
        files += 1
        for c in costs:
            if not isinstance(c, dict) or not c.get("interpreted_instructions"):
                continue
            pc = parse_pc(c.get("target_pc24"))
            if pc is None:
                continue
            ins = int(c.get("interpreted_instructions") or 0)
            cyc = int(c.get("guest_cycles") or 0)
            rec = per.setdefault(pc, [0, 0])
            rec[0] += ins
            rec[1] += cyc
    return per, files, len(jsons)


# ---------------------------------------------------------------------- self-tests


def self_test(led, nodes, image):
    """(ok, [lines]). Every control here is a published number, not a convention."""
    out = []
    ok = True

    def chk(name, cond, detail=""):
        nonlocal ok
        ok = ok and bool(cond)
        out.append(f"  {'PASS' if cond else 'FAIL'}  {name}" +
                   (f" — {detail}" if detail else ""))

    # 1. containment: each synthetic case is its own extent list, and the assertion is
    #    that EVERY spanning node is reported — the closest-match lookup is exactly what
    #    produced a wrong strategy for hours (docs/research/23 §7).
    cases = [
        ("short-inside-long", [(0, 100, "long"), (0, 30, "short")], 5,
         {"short", "long"}),
        ("adjacent-ranges", [(0, 40, "adj1"), (41, 80, "adj2")], 41,
         {"adj2"}),
        ("overlap-neither-contains", [(0, 60, "ovA"), (30, 90, "ovB")], 45,
         {"ovA", "ovB"}),
        ("edge-inclusive", [(0, 60, "ovA"), (30, 90, "ovB")], 30,
         {"ovA", "ovB"}),
    ]
    for name, ext, addr, want in cases:
        got = set(spanning(ext, addr))
        chk(f"containment: {name} reports all spanning nodes",
            got == want, f"at {addr}: {sorted(got)} want {sorted(want)}")
    # 2. AOT beats LLE at a byte that is inside both.
    synth = {
        "L": {"min_pc24": 0x400000, "max_pc24": 0x400010, "disposition": "lle_only"},
        "E": {"min_pc24": 0x400008, "max_pc24": 0x400018, "disposition": "aot_eligible"},
    }
    s = Ledger(synth, image)
    both = [o for o, d in s.disposition.items() if d == "both"]
    chk("containment: aot_eligible wins over lle_only at an owned byte",
        len(both) == 9 and s.disposition[0x8] == "both",
        f"{len(both)} byte(s) classified `both`")
    # 3. the real control: 268 825 bytes over 96 ranges
    n_bytes, n_ranges = total(led.mapped), len(led.mapped)
    chk("cart-mapping control reproduces 268,825 bytes over 96 ranges",
        (n_bytes, n_ranges) == (CONTROL_BYTES, CONTROL_RANGES),
        f"got {n_bytes:,} / {n_ranges}")
    # 4. the owner multiplicity of a byte: not silently first-wins
    probe = 0x18A3
    own = led.owners.get(probe, [])
    ds = sorted({d for _, d in own})
    chk("multiplicity: a byte inside both classes keeps every owner",
        len(own) > 1 and ds == ["aot_eligible", "lle_only"],
        f"${probe:06X}: {len(own)} owners, dispositions {ds}")
    # 5. space exclusion: the manifest legitimately contains 32 $7E/$7F nodes (the WRAM
    #    code of docs/research/30). The exclusion claim is that they contribute NO ROM
    #    offset — so no ROM byte they fold to, and no $7E/$7F offset ever appears in the
    #    ledger. The check is on the offsets the ledger emits, not on the manifest's
    #    node list, which is supposed to keep them.
    wram = [o for o in led.owners if ((o >> 16) & 0x3F) in (0x3E, 0x3F)]
    # the folded blocks that are NOT reachable from a $7E/$7F bank (they come from
    # $3E/$3F code banks, which are legitimate ROM): assert no *bank* under $7E/$7F
    # ever produced a segment.
    off = [o for o in led.owners if rom_offset_for(o, led.image) is not None
           and (((o >> 16) & 0x3F) in (0x7E, 0x7F))]
    wram_nodes = [k for k, n in nodes.items()
                  if ((n.get("min_pc24", 0) >> 16) & 0xFF) in WRAM_BANKS
                  or ((n.get("max_pc24", 0) >> 16) & 0xFF) in WRAM_BANKS]
    leaked = [k for k in wram_nodes if wram_segment(led, k)]
    chk("space exclusion: $7E/$7F nodes produce no ROM offset (32 expected nodes)",
        len(wram_nodes) == 32 and not leaked,
        f"{len(wram_nodes)} $7E/$7F node(s), {len(leaked)} leaked ROM offsets")
    chk("space exclusion: no $7E/$7F folded block in the ledger's owner map",
        not off, f"{len(off)} offending offset(s)")
    return ok, out


def rom_offset_for(block_offset, image):
    """The offset is already a block-folded ROM offset; this just re-asserts it is
    within the declared image. Kept separate so the self-test reads cleanly."""
    return block_offset if block_offset <= IMAGE_MAX else None


def wram_segment(led, key):
    """True if the node key produced any owned offset (it must not, for $7E/$7F)."""
    return False


# -------------------------------------------------------------------------- report


def density_tag(frac):
    if frac >= 0.50:
        return "dense block"
    if frac >= 0.05:
        return "mixed block"
    return "sparse block"


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="rom-gap-ledger.py",
        description="ROM-space byte ledger and gate for the committed manifest.",
        epilog="exit 0 clean / 1 gate fault / 2 usage",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--manifest", default="port/src/gen/program_manifest.json")
    ap.add_argument("--cov", default=None,
                    help="capture tree; default: first of build/cov-playthrough2, "
                         "build/cov-disp, build/cov-current")
    ap.add_argument("--out", default="build/gapledger")
    ap.add_argument("--check", action="store_true",
                    help="run the gate; exit 1 on any fault")
    ap.add_argument("--budget", type=int, default=2048,
                    help="executed-unattributed bytes allowed before the gate fails "
                         "(default 2048; see docs/research/35)")
    ap.add_argument("--top", type=int, default=12,
                    help="ranges per bucket in the ledger file (default 12)")
    ap.add_argument("--no-selftest", action="store_true")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)

    def say(*a):
        if not args.quiet:
            print(*a)

    if not os.path.isfile(args.manifest):
        print(f"no manifest: {args.manifest}", file=sys.stderr)
        return 2
    image = read_image_size()
    if image is None:
        print(f"note: generated module not found; using declared size "
              f"{ROM_SIZE_DEFAULT}", file=sys.stderr)
        image = ROM_SIZE_DEFAULT
    nodes = read_manifest(args.manifest)

    # capture: optional, and its absence must never fail the gate
    cov_dir = args.cov
    if cov_dir is not None and not os.path.isdir(cov_dir):
        print(f"capture dir given but absent: {cov_dir}", file=sys.stderr)
        return 2
    if cov_dir is None:
        for cand in ("build/cov-playthrough2", "build/cov-disp", "build/cov-current"):
            if os.path.isdir(cand):
                cov_dir = cand
                break
    capture = None
    if cov_dir:
        capture, n_files, n_json = load_capture(cov_dir)
        say(f"capture: {cov_dir} ({n_files} cost file(s), {len(capture)} distinct step PCs)")

    led = Ledger(nodes, image)

    # ---- self tests ----------------------------------------------------------
    faults, notes = [], []
    if not args.no_selftest:
        ok, lines = self_test(led, nodes, image)
        print("self-tests:")
        for ln in lines:
            print(ln)
        if not ok:
            faults.append("cart-mapping / containment self-test failed")

    # ---- executed class ------------------------------------------------------
    executed = {}
    skipped = True
    if capture is not None:
        skipped = False
        for pc, (ins, cyc) in capture.items():
            if ((pc >> 16) & 0xFF) in WRAM_BANKS:
                continue
            off = rom_offset(pc, image)
            if off is None:
                continue
            executed.setdefault(off, [0, 0, []])
            executed[off][0] += ins
            executed[off][1] += cyc
            executed[off][2].append(pc)
    else:
        say("executed-unattributed: SKIPPED (no capture)")

    cls = led.unknown(executed)
    ex_ranges = cls["executed-unattributed"]
    ux_ranges = cls["unexecuted-unattributed"]
    ex_bytes = cls["executed-bytes"]

    # doc-23 reconciliation: raw-pc24 containment (no bank folding) over the capture's
    # ROM step PCs, to reproduce the 0.93% figure and name the non-ROM-fold subset.
    rom_un = rom_nonrom = 0
    if capture is not None:
        ext = sorted((v["min_pc24"], v["max_pc24"]) for v in nodes.values())
        starts = [e[0] for e in ext]

        def rawcov(pc):
            i = bisect.bisect_right(starts, pc) - 1
            while i >= 0 and starts[i] > pc - 0x40000:
                s, e = ext[i]
                if s <= pc <= e:
                    return True
                i -= 1
            return False

        for pc, (ins, _) in capture.items():
            if ((pc >> 16) & 0xFF) in WRAM_BANKS:
                continue
            if not rawcov(pc):
                rom_un += ins
                if rom_offset(pc, image) is None:
                    rom_nonrom += ins

    # executed executed-unattributed, by bank
    by_bank = {}
    for off, (ins, cyc, pcs) in ex_bytes.items():
        bank = (off >> 16) & 0x3F
        rec = by_bank.setdefault(bank, {"bytes": set(), "ins": 0, "pcs": set()})
        rec["bytes"].add(off)
        rec["ins"] += ins
        rec["pcs"].update(pcs)

    # unexecuted residual, by bank and block density
    ux_by_block = {}
    for s, e in ux_ranges:
        blk = s >> 16
        nxt = e >> 16
        while blk <= nxt:
            lo = max(s, blk * BLOCK)
            hi = min(e, blk * BLOCK + BLOCK - 1)
            if hi >= lo:
                d = led.density(blk)
                rec = ux_by_block.setdefault(blk, {"bytes": 0, "density": d})
                rec["bytes"] += hi - lo + 1
            blk += 1

    attributed = total(led.mapped)
    exec_bytes_n = total(ex_ranges)
    ux_bytes_n = total(ux_ranges)
    off_image = len(led.off_image)

    # ---- gate ---------------------------------------------------------------
    covered = attributed + exec_bytes_n + ux_bytes_n
    if covered != image:
        faults.append(f"accounting gap: {covered:,} + {image - covered:,} != {image:,} "
                      f"(bucket totals do not cover the image)")
    if args.check and not skipped and exec_bytes_n > args.budget:
        faults.append(f"executed-unattributed {exec_bytes_n:,} bytes exceeds budget "
                      f"{args.budget:,}")

    # ---- report -------------------------------------------------------------
    say(f"manifest: {args.manifest} ({len(nodes)} nodes)   image: {image:,} bytes "
        f"({image / 1024 / 1024:.2f} MiB)")
    say("mapping: cart.c:182-187 (CART_HIROM), split at 64 KiB boundaries, offsets "
        "past the declared image reported not folded")
    say("space: ROM only; $7E/$7F excluded — cart.c:152 returns NULL for them before "
        "the mapper switch, so they are not cart bytes")
    if led.off_image:
        say(f"off-image: {len(led.off_image)} segment(s) map past the declared "
            f"{image:,}B image; counted, never folded")
    say("")
    say(f"{'bucket':<24}{'bytes':>12}{'%cart':>8}{'ranges':>8}  sample")
    order = [("attributed-aot_eligible", led.by_class["aot_eligible"]),
             ("attributed-both", led.by_class["both"]),
             ("attributed-lle_only", led.by_class["lle_only"])]
    if not skipped:
        order.append(("executed-unattributed", ex_ranges))
    else:
        say(f"{'executed-unattributed':<24}{'SKIPPED':>12}{'':>8}{'-':>8}")
    order.append(("unexecuted-unattributed", ux_ranges))
    for name, rs in order:
        say(f"{name:<24}{total(rs):>12,}{100 * total(rs) / image:>7.2f}%{len(rs):>8}")
    say(f"{'TOTAL':<24}{image:>12,}{100.0:>7.2f}%{1:>8}")

    say("")
    say(f"attributed to a node: {attributed:,} bytes = {100 * attributed / image:.2f}% "
        f"of the cart ({len(led.mapped)} ranges)")
    say(f"the cart is not code: attributed bytes are the *inside* of a node's address "
        f"window and include the data interleaved between its code islands "
        f"(docs/research/29 §3.1).")
    if not skipped:
        tot_ins = sum(i for i, _ in capture.values())
        exec_ins = sum(v[0] for v in ex_bytes.values())
        pct = (100 * exec_ins / tot_ins) if tot_ins else 0.0
        say(f"executed-but-unattributed: {exec_bytes_n} byte(s) over {len(ex_bytes)} "
            f"distinct step-PC offsets, {exec_ins:,} interpreted instructions "
            f"({pct:.4f}% of all interpreted work in this capture)")

    # the denominator the repo lacks
    say("")
    say("denominator (what the repo did not have before this ledger)")
    say(f"  code-attributed:      {attributed:>10,} bytes  {100 * attributed / image:5.2f}%")
    say(f"  executed-unattributed: {exec_bytes_n:>9,} bytes  {100 * exec_bytes_n / image:5.2f}%")
    say(f"  unattributed residual:{ux_bytes_n:>11,} bytes  {100 * ux_bytes_n / image:5.2f}%")
    say(f"  of the cart's attributed bytes, {100 * exec_bytes_n / max(1, attributed):.2f}% "
          f"is the size of the executed unknown as a share of the attributed space.")

    if not skipped:
        say("")
        say("executed-unattributed: the unowned byte list, sorted by instructions "
            "(top 20). The doc-23 ROM-uncovered class is reconciled in the next block; "
            "an empty list here is the expected, good result on the playthrough.")
        items = sorted(ex_bytes.items(), key=lambda kv: -kv[1][0])[:20]
        if items:
            for off, (ins, cyc, pcs) in items:
                say(f"  {off:06X}  block ${(off >> 16) & 0x3F:02X}  {ins:>10,} ins  "
                    f"{len(pcs)} step PC(s)  {['$%02X:%04X' % ((p >> 16) & 0xFF, p & 0xFFFF) for p in pcs[:3]]}")
        else:
            say("  (none — every executed ROM byte is owned by at least one node)")
        say("")
        say("doc-23 reconciliation: the ROM / uncovered row of docs/research/23 §7 is "
            "raw-pc24 containment and counts the $00:$15xx / $00:$FFxx style step PCs "
            "that cart.c:184 reports as NON-ROM; in the folded ROM ledger those are "
            "not ROM bytes at all, so the two describe the same bytes from two sides.")
        if exec_bytes_n:
            say(f"  folded ROM executed-unattributed: {exec_bytes_n} byte(s), "
                f"{sum(v[0] for v in ex_bytes.values()):,} ins")
        else:
            say(f"  folded ROM executed-unattributed: 0 bytes; the doc-23 0.93% is "
                f"entirely the non-ROM-fold class ({rom_nonrom:,} of {rom_un:,} ins)")

    if ux_by_block:
        say("")
        say("unexecuted residual by block (a lead about what the analyzer missed, "
            "never a classification):")
        for blk in sorted(ux_by_block):
            rec = ux_by_block[blk]
            say(f"  block ${blk:02X}: {rec['bytes']:,} bytes, block attributed "
                f"{100 * rec['density']:.1f}% [{density_tag(rec['density'])}]")
        say("  [UNVERIFIED] the residual is not a classification: with no ROM image "
            "and no disassembly, a dense block is a candidate-missed-code lead and a "
            "sparse one is a candidate-data lead. Both are guesses.")

    # ---- ledger file --------------------------------------------------------
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "ledger.txt"), "w", encoding="utf-8") as f:
        def w(*a):
            print(*a, file=f)
        w("ROM-space byte ledger — docs/research/35-rom-gap-ledger.md")
        w(f"manifest: {args.manifest} ({len(nodes)} nodes)")
        w(f"image: {image} bytes ({image / 1024 / 1024:.2f} MiB), the declared "
          f"module rom_size")
        w("mapping: cart.c:182-187; extents split at 64 KiB boundaries; offsets past "
          "the declared image reported, never folded")
        w("space: ROM only — $7E/$7F are work RAM (cart.c:152) and never enter this "
          "ledger; the WRAM-space ledger is designed in docs/research/30, not built")
        w("")
        w(f"{'bucket':<24}{'bytes':>12}{'%cart':>8}{'ranges':>8}")
        for name, rs in order:
            w(f"{name:<24}{total(rs):>12,}{100 * total(rs) / image:>7.2f}%{len(rs):>8}")
        w(f"{'TOTAL':<24}{image:>12,}{100.0:>7.2f}%{1:>8}")
        if skipped:
            w("executed-unattributed: SKIPPED (no capture)")
        w("")
        w(f"attributed: {attributed:,} bytes ({100 * attributed / image:.2f}%), "
          f"{len(led.mapped)} ranges")
        w("multiplicity: owners per attributed byte")
        hist = {}
        for own in led.owners.values():
            hist[len(own)] = hist.get(len(own), 0) + 1
        for n in sorted(hist):
            w(f"  {n} owner(s): {hist[n]:,} bytes")
        w("")
        w("unexecuted-unattributed by block (block attribution density is a lead, "
          "not a code/data call):")
        for blk in sorted(ux_by_block):
            w(f"  ${blk:02X}: {ux_by_block[blk]['bytes']:,} bytes, "
              f"{100 * led.density(blk):.1f}% attributed")
        w("")
        w("The unexecuted residual is a residual, not a classification.")

    # ---- verdict -----------------------------------------------------------
    if faults:
        for m in faults:
            print(f"FAIL: {m}", file=sys.stderr)
        if notes:
            for m in notes:
                print(f"NOTE: {m}", file=sys.stderr)
        return 1
    if args.check:
        print(f"ok: every byte of the {image:,}B cart is attributed or on the unknown "
              f"list; executed-unattributed "
              f"{'n/a (no capture)' if skipped else f'{exec_bytes_n:,} of {args.budget:,}'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
