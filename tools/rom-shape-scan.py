#!/usr/bin/env python3
"""ROM byte-dump shape scanner for tools/check-no-rom.sh.

Why this exists: the name/size gate cannot see ROM machine code transcribed as
prose. It missed three separate times because the dumps it needed to catch are
inside markdown prose -- key/value lines, markdown table columns, backticked runs
inside a sentence, and a `file bytes:` line inside a fence -- none of which a file
extension or a file-size check can see. So the detection here is a SHAPE: a run of
at least MIN bytes written as two-hex-digit tokens, plus a prose-layout context.
Deliberately narrower than a byte-count threshold; see "Why a count of bytes alone
is not enough" below.

Modes:
  (no args)              report matches to stderr, exit 1 if any, 0 if none.
  --strict               publication mode: matches are FAIL, exit 1.
  --baseline [--check]  --baseline writes the exclusion list, --check only reports
                        un-baselined matches.

The exclusion list (tools/no-rom-shapes-excluded) applies in default mode ONLY, and is
consulted only when STRICT is off. Assembly never reads it, so it cannot hide a dump
from the release: that is the point of the split.

Scope, and the boundary worth naming. This scanner covers prose dumps only: files
under docs/, derived-stage/ and derived/. The tooling tree (tools/, port/, host/) is
outside that scan by design -- a >=8-byte hex run in program source is a constant
table or a byte array, which is exactly why the shape rule needs the layout filter to
work at all, and which tooling would need a different check to inspect, with different
false positives. The exception is SELF_SCAN_PATHS below: the gate's own two files are
scanned, and scanned more strictly than the docs tree (byte run only, no layout filter,
no exclusion list), because a tool that carries its own detection inside itself is the
failure the first version of this file actually made. That is a scope decision, not a
proof of correctness elsewhere in tools/.

The threshold is 8 bytes, not a higher count, because the smallest genuine dump found
in the tree is 8 bytes, and every real dump has >=8 bytes; the four layouts named above
include an 8-byte `code probe` table row and an 8-byte list row. The false positive the
CONTEXT filter must reject -- and does -- is a 16-byte table of the SMK command set,
`NN`, `NN`, ... (release-public/THIRD_PARTY_ATTRIBUTION.md:329). Its context is a
hand-written list of a command set, and its tokens are comma-separated -- never
space-separated -- so no space-run matches it at all. The line has no address either,
so the context filter rejects it on the layout side too.

Why a count of bytes alone is not enough: the tree carries a line with eight two-digit
tokens that is not a dump at all, `union: 3,713 discovery tuples ... banks:
{7E, C0, C1, C2, C3, C5, D4, EE}`
(docs/status/2026-12-07-aot-promotion-slices.md:765). A pure count would flag the bank
list of every status note ever written. So the detector requires the dump to sit next to
an address, or under a colon-label, or inside a markdown table row: the three prose
layouts the dumps actually use. That bank line is none of those three -- and inside a
markdown table it *does* trip the shape and has to be named in the baseline, where
the development tree's curation record puts it. This is also why the detector cannot see contiguous
blobs like port/recomp/bank7e.cfg's `ram_routine` payloads at all; no space-run can
match a contiguous blob. Those are curate-then-gate per the development tree's curation record.
"""
import fnmatch
import os
import re
import subprocess
import sys
from collections import defaultdict

# The scanner is NOT exempt from its own rule, and it carries no dump of its own.
# The comment block below is an ILLUSTRATION and must not contain real byte runs:
# the first version of this file quoted a real 8-byte table row and a real 16-byte
# inline run, which are the same class the gate detects -- and the scanner could
# never see them, because a file under tools/ is outside PROSE_DIRS and its own
# pattern is a regex, not a byte run. So this file is scanned by a SECOND pass over
# SELF_SCAN_PATHS, using the same rule with no layout filter: a comment can look
# exactly like a dump and be only a comment, so the layout filter would suppress a
# real one; and with no exclusion list for tools/, any hit here is a hard failure.
# The illustrative layouts below therefore use placeholders (NN, ADDR), never bytes.
#
# Layouts that carry ROM-derived byte dumps in prose. Four shapes seen in the tree:
#   fenced key: value            `  vanilla @ 0xADDR: NN NN NN ...`
#   markdown table columns       `| code probe `...` | `NN NN NN NN NN NN NN NN` |`
#   backticked inline runs       `$BX:ADDR  NN NN NN NN NN NN NN NN ...`
#   a file-bytes line in a fence `:ADDR file bytes: NN NN NN ...`
#
# The run must be space/tab separated. Commas are NEVER separators: the only other
# byte-list layout in this repo is the ram_routine payload in port/recomp/*.cfg,
# which is a contiguous hex blob that no space-separated run can ever match, and
# which is handled separately by curate-then-gate (the development tree's curation record). A run
# across commas would therefore have to be counted in a different gate.
SELF_SCAN_PATHS = ("tools/rom-shape-scan.py", "tools/no-rom-shapes-excluded")
MIN_BYTES = 8               # >= 8 two-hex tokens, the shortest real dump is 8
EXCLUDED_PATH = "tools/no-rom-shapes-excluded"
HEX_RUN = re.compile(r"(?<![0-9A-Fa-f])([0-9A-Fa-f]{2}(?:[ \t]+[0-9A-Fa-f]{2}){7,})(?![0-9A-Fa-f])")

# Second, separate class: ROM machine code in a COMMITTED CONFIG, caught by the
# construct name rather than by a byte shape -- see the scan_cfg() docstring below.
# The layout filter and the byte-shape self-test cannot classify this payload, so it
# is a different rule, not another layout of the same rule.
CFG_CONSTRUCTS = ("port/recomp/bank*.cfg",)
# A payload is the *even* run of hex that the capture tool emits, so it has no
# leading, trailing or embedded odd-length state to tolerate: a construct line whose
# payload is odd is a truncated body, and a payload shorter than a 6502 min-instruction
# pair is not machine code at all. Both are rejected by the shape, never length-gated
# on payload size. Trailing \r is tolerated (CRLF checkouts); embedded whitespace is
# not, because no committed line carries it -- see the self-test.
CFG_PAYLOAD = re.compile(r"^ram_routine[ \t]+([0-9A-Fa-f]{4,})[ \t]+([Mm][0-9][Xx][0-9a-fA-F])[ \t]+((?:[0-9A-Fa-f]{2})+)\s*$")

# Set in the environment of the nested --strict run that the self-test's exit-contract
# cases spawn, so that run does not run the self-test again (it would recurse forever,
# one process and one temp dir per level). Never set outside the self-test.
SELFTEST_GUARD = "ROM_SHAPE_SCAN_NO_SELFTEST"

# Layouts that carry ROM-derived byte dumps in prose. A run of bytes in program
# source is a constant table; in prose it is a quote of the cartridge's bytes.
PROSE_DIRS = ("docs/", "derived-stage/", "derived/")

# Context words proving the line is a property of the game, not a memory dump:
# the line names a hash/digest/checksum/hash, or a colour, or a `#abcdef` colour.
ANNOTATION = re.compile(r"sha|digest|checksum|hash|verified|color|colour|#[0-9a-fA-F]{3,8}\b", re.I)


def hex_run(line: str):
    """Longest space/tab-separated two-hex run and its length in bytes."""
    best = None
    for m in HEX_RUN.finditer(line):
        n = len(m.group(1).split())
        if best is None or n > best[1]:
            best = (m, n)
    return best


def annotated(line: str) -> bool:
    """A digest/checksum/colour on this line marks it as not a ROM dump."""
    return bool(ANNOTATION.search(line))


def prose_context(line: str) -> bool:
    """Is the dump presented as a quote of bytes read out of something?

    A hex dump by SHAPE (>= MIN_BYTES bytes) next to an address, OR prefixed by a
    word+colon (key/value, log prefix, a `file bytes:` line), OR inside a markdown
    table row: the row layout puts a column on its own without an address, so the
    row delimiter itself is the prose context that catches a table-only dump.
    """
    if re.search(r"(?:\$|0x|:)\s*[0-9A-Fa-f]{4,}\b", line):
        return True
    if re.search(r"\b[\w .:+/-]{2,}:\s*[0-9A-Fa-f]{2}\b", line):
        return True
    if "|" in line:
        return True
    return False


def scan_line(line: str):
    """(byte_count, keepable) for one line; keepable=False is the self-scan answer."""
    run = hex_run(line)
    if run is None or run[1] < MIN_BYTES:
        return None, False
    if annotated(line) or not prose_context(line):
        return run[1], False
    return run[1], True


def scan(repo: str, files: list[str]):
    """(path, line_no, line, byte_count) for every match, unsorted."""
    hits = []
    for rel in files:
        if not rel.startswith(PROSE_DIRS):
            continue
        try:
            with open(os.path.join(repo, rel), encoding="utf-8", errors="replace") as fh:
                for n, line in enumerate(fh, 1):
                    line = line.rstrip("\n")
                    found, keep = scan_line(line)
                    if found is None or not keep:
                        continue
                    hits.append((rel, n, line, found))
        except OSError:
            continue
    return hits


def scan_self(repo: str) -> list:
    """The scanner's OWN file, checked by the same byte shape with no layout filter.

    A comment in a scanner can look exactly like a dump while being only a comment,
    so the layout filter would suppress a real one. So this pass takes any
    >= MIN_BYTES run as a hit, and self-scan files get no exclusion list: a hit is
    a hard failure. Placeholders (NN, ADDR) must keep this list empty by hand.
    """
    hits = []
    for rel in SELF_SCAN_PATHS:
        try:
            with open(os.path.join(repo, rel), encoding="utf-8", errors="replace") as fh:
                for n, line in enumerate(fh, 1):
                    line = line.rstrip("\n")
                    found, _ = scan_line(line)
                    if found is None:
                        continue
                    hits.append((rel, n, line, found))
        except OSError:
            continue
    return hits


def scan_cfg(repo: str, files: list[str]):
    """(path, line_no, line, mode, n_bytes) for ROM payloads in a build config.

    A `ram_routine` line in a tracked `port/recomp/*.cfg` is a machine-code body
    captured out of WRAM, which is the cartridge's code read out of the cartridge's
    RAM. No shape rule can classify that payload: the same four-token layout is
    produced with 2 bytes and 407 bytes of hex, and it is indistinguishable by
    layout from a `symbol` or `func` line -- whose address-only payload is exactly
    what the gate does WANT in a published tree. It is the one construct whose ROM
    content is provenance, not shape, so this class keys on the construct name and
    on the payload's hex bytes. NEVER gate on payload length: `ram_routine
    7e5744 M1X0 1860` carries just 2 bytes and is the same failure as its 814-char
    sibling. The construct rule can only ever fire on a name under CFG_CONSTRUCTS.

    Scope note: the prose rule above never sees these files at all (PROSE_DIRS), and
    its self-test is a byte shape with a layout filter -- a rule that could neither
    see this payload nor say which construct it is. This class is what closes that
    hole in the *public tree*, which is the whole point of the --strict release gate.
    """
    hits = []
    for rel in files:
        if not any(fnmatch.fnmatch(rel, g) for g in CFG_CONSTRUCTS):   # bank-family configs
            continue
        try:
            with open(os.path.join(repo, rel), encoding="utf-8", errors="replace") as fh:
                for n, line in enumerate(fh, 1):
                    m = CFG_PAYLOAD.match(line.rstrip("\n").rstrip("\r"))
                    if m:
                        hits.append((rel, n, line.rstrip("\n"),
                                     m.group(2), len(m.group(3)) // 2))
        except OSError:
            continue
    return hits


def read_excluded(repo: str):
    """(file, line_no) entries reviewed and held off for the default mode.

    The file lives under tools/, outside PROSE_DIRS, so the prose scan never reads
    it; this dedicated reader is what proves the baseline carries no dump of its own.
    """
    entries = set()
    path = os.path.join(repo, EXCLUDED_PATH)
    if not os.path.isfile(path):
        return entries
    with open(path, encoding="utf-8") as fh:
        for raw in fh:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            f, _, n = line.partition(":")
            if n.isdigit():
                entries.add((f, int(n)))
    return entries


def write_excluded(repo: str, hits) -> None:
    # Only prose hits are baselined (main() passes `hits`); a construct hit is never
    # suppressible, and its report format carries a mode token this file never has.
    grouped = defaultdict(set)
    for rel, n, _, _ in hits:
        grouped[rel].add(n)
    header = (
        "# Exclusion list for tools/check-no-rom.sh --shapes (default mode).\n"
        "#\n"
        "# Regenerated by --shapes-baseline; see check-no-rom.sh for semantics.\n"
        "# Entries name lines, not files: an entry suppresses that one line only.\n"
        "# Publication assembly never consults this file (--strict ignores it).\n"
        "#\n"
        f"# {len(hits)} entries over {len(grouped)} files, regenerated at "
        "assembly time after scrubbing.\n\n")
    with open(os.path.join(repo, EXCLUDED_PATH), "w", encoding="utf-8") as out:
        out.write(header)
        for rel in sorted(grouped):
            for n in sorted(grouped[rel]):
                out.write(f"{rel}:{n}\n")


def _selftest_construct() -> int:
    """Prove the config-construct rule detects a payload -- and proves nothing else.

    The failure this guards against has this form: a rule that silently matches no
    payload at all reports a clean tree, and a clean tree from a dead rule is
    indistinguishable from a clean tree from a working one. The byte rule's history
    (see the note at the top of check-no-leaks.py's --selftest) is a gate that stayed
    green across three broken revisions, because every one of them walked only the
    code path its author had in mind. So this asserts the rule on synthetic payloads
    AND on their look-alikes, and asserts the *exit code* of a real --strict run
    rather than trusting a hit count -- the two things that could fool a release.
    Synthetic content only, never bytes read out of a real ROM.

    0: the rule is alive, its look-alikes are silent, exit codes hold.
    1: a rule is dead, a look-alike fired, or the exit contract moved; reporting
      zero hits in a tree that carries a payload is not evidence of a clean tree.
    """
    import tempfile as _tf

    def probe(text: str, rel: str = "port/recomp/bank_probe.cfg"):
        """scan_cfg over one synthetic tracked file, nested dir included."""
        with _tf.TemporaryDirectory() as td:
            d = os.path.join(td, os.path.dirname(rel))
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(td, rel), "w", encoding="utf-8") as fh:
                fh.write(text)
            return scan_cfg(td, [rel])

    LONG = "00AA" * 203                        # the committed 407-byte-sibling shape
    MODES = ("ram_routine 7e0000 M0X0 aabb\n"
             "ram_routine 7e0001 M0X1 ccddeff\n"
             "ram_routine 7e0002 M1X0 eeff\n"
             "ram_routine 7e0003 M1X1 f00d\n")
    LOOK = ("symbol 7e765d sub_7E765D\n"
            "func 7e1000 sub_7E1000\n"
            "org 1860\n")
    HIT = "ram_routine 7e5744 M1X0 1860\n"

    cases = [
        # name, file text, hits the rule must report
        ("2-byte payload (the 1860 shape, never length-gated)", HIT, 1),
        ("long contiguous payload", f"ram_routine 7e765d M1X0 {LONG}\n", 1),
        # one line among them is not a construct line at all (the `ckkt` line)
        ("every committed mode token, one unrelated line among them", MODES, 3),
        ("whitespace and CRLF tolerance",
         "ram_routine\t7e0004\tM1X0\t\tab\r\n", 1),
        ("look-alikes: symbol, func, org carry address text only", LOOK, 0),
        ("a one-byte payload still fires — length is never the test",
         "ram_routine 7e0005 M1X0 ab\n", 1),
        ("a mode token that is really more hex, so not a mode",
         "ram_routine 7e0006 aabb 11223344\na", 0),
        ("no payload at all", "ram_routine 7e0007 M1X0\n", 0),
    ]
    bad: list[str] = []

    def fail(msg: str) -> None:
        print(f"selftest: {msg}", file=sys.stderr)
        bad.append(msg)

    for name, text, want in cases:
        try:
            hits = probe(text)
        except Exception as exc:                     # noqa: BLE001 - surface, never mask
            fail(f"{name}: scan_cfg raised {exc!r}")
            continue
        if len(hits) != want:
            fail(f"{name}: expected {want} hit(s), got {len(hits)} "
                 f"{[(h[1], h[4]) for h in hits]}")
        # every hit must report a real payload size (>=1 byte) and a mode token
        if want and hits and not all(h[4] >= 1 and h[3].startswith("M") for h in hits):
            fail(f"{name}: a hit carried no payload count or no mode token")

    # The glob is the whole scope control: outside it, nothing may be read.
    if probe(HIT, rel="src/game_rtl.c"):
        fail("scope leak: a source file outside CFG_CONSTRUCTS was read")
    if probe(HIT, rel="docs/bank7e.cfg"):
        fail("scope leak: a doc named bank7e.cfg was read")
    # ...and inside it, every bank-family name must be read: the rule is not
    # bank7e-specific, so a differently named bank file is not exempt.
    for base in ("bank7e.cfg", "bankc0.cfg", "bank00.cfg", "bankFFFF.cfg",
                 "banksa.cfg", "bank99.cfg", "bank10.cfg"):
        if len(probe(HIT, rel=f"port/recomp/{base}")) != 1:
            fail(f"glob: {base} is outside CFG_CONSTRUCTS")
    # ...and inside it, only the bank-family CONFIG name may be read. The rule is
    # not bank7e-specific, so any bank token counts, but a sibling directory, a
    # different extension, or an unrelated file in the same directory stay out.
    for base in ("bankc0.cfg", "bank00.cfg", "bankFFFF.cfg", "banksa.cfg",
                 "bank99.cfg", "bank10.cfg", "bank9.cfg"):
        if len(probe(HIT, rel=f"port/recomp/{base}")) != 1:
            fail(f"glob: {base} is outside CFG_CONSTRUCTS")
    for name in ("ba7.cfg", "ank7e.cfg", "bank7e.cfgx", "cfg/bank7e.cfg",
                 "bank/bank7e.cfg", "bank/bank7e", "bank7e", "bank7e.cfg.bak",
                 "bank7e.CFG/bank7e.CFG", "port/recomp/bank7e/symbols.toml",
                 "src/bank7e.cfg", "bank7e.jsonl", "bank7e", "bank.cfg",
                 "bank7e.cfg/sub.py"):
        if probe(HIT, rel=name):
            fail(f"glob: {name} matched CFG_CONSTRUCTS")

    # The real assertion: --strict must exit 1 on a tracked payload and 0 without
    # one. Exit code, not hit count, is what a release gate has to get right.
    def strict_exit(text: str, rel: str = "bank7e.cfg") -> int:
        with _tf.TemporaryDirectory() as td:
            try:
                subprocess.run(["git", "init", "-q"], cwd=td, check=True)
                p = os.path.join(td, "port", "recomp")
                os.makedirs(p, exist_ok=True)
                with open(os.path.join(p, rel), "w", encoding="utf-8") as fh:
                    fh.write(text)
                subprocess.run(["git", "add", "-A"], cwd=td, check=True)
                # Every --strict run re-runs this self-test (main(), below), so this
                # nested --strict would recurse: selftest -> strict -> selftest -> ...
                # Each level spawned a process and a temp dir and never terminated.
                # It exhausted /tmp's inodes on 2026-12-14. The guard is set here and
                # honoured there; the *outer* invocation still always self-tests.
                env = dict(os.environ)
                env[SELFTEST_GUARD] = "1"
                r = subprocess.run([sys.executable, __file__, "--strict"], cwd=td,
                                   capture_output=True, text=True, env=env)
            except Exception as exc:                 # noqa: BLE001
                fail(f"exit contract: could not build probe tree ({exc!r})")
                return -1
        return r.returncode

    if strict_exit(HIT) != 1:
        fail("--strict returned 0 while a payload-bearing config line was tracked")
    if strict_exit(LOOK) != 0:
        fail("--strict did not return 0 on a cfg with no payload line")

    if bad:
        return 1
    print(f"selftest: ok ({len(cases)} construct cases + 11 glob names + 2 exit "
          "contract cases): the rule detects a payload, its look-alikes, its scope.")
    return 0


def main() -> int:
    repo = subprocess.run(["git", "rev-parse", "--show-toplevel"],
                          capture_output=True, text=True, check=True).stdout.strip()
    args = sys.argv[1:]
    if "--selftest" in args:
        return _selftest_construct()
    strict = "--strict" in args
    baseline = "--baseline" in args
    check_only = "--check" in args

    tracked = subprocess.run(["git", "ls-files", "-z"], capture_output=True, check=True)
    files = [f.decode() for f in tracked.stdout.split(b"\0") if f]
    hits = scan(repo, files)
    cfg_hits = scan_cfg(repo, files)

    if baseline and not check_only:
        write_excluded(repo, hits)
        print(f"baseline: wrote {len(hits)} entries to {EXCLUDED_PATH}")
        return 0

    # Self-scan before anything else. The two gate files live under tools/, so the
    # prose scan cannot see them at all: a tool that trips its own rule in its own
    # source has to fail even a tree that is otherwise dump-free, and a tool that
    # quoted bytes in its exclusion list would then silently suppress those lines.
    # So both files are scanned by the same byte rule with NO layout filter and no
    # exclusion of their own.
    self_hits = scan_self(repo)
    if self_hits:
        print(f"FAIL: {len(self_hits)} ROM byte-dump line(s) in the gate's own files "
              f"(illustrations must use placeholders, never bytes):",
              file=sys.stderr)
        for rel, n, line, k in sorted(self_hits):
            print(f"  {rel}:{n}: {k} bytes :: {line.strip()[:110]}", file=sys.stderr)
        return 1

    # Byte shape and construct shape are checked in the same pass over the tree; a
    # rule that never matches anything and silently reports zero belongs to the one
    # place that can prove it, and the byte rule's own self-scan has already failed
    # us that way once. So the rule proves itself against a synthetic payload at
    # every invocation, before any verdict is printed: see _selftest_construct(),
    # which must never return nonzero or this gate stops being a gate.

    if not os.environ.get(SELFTEST_GUARD) and _selftest_construct() != 0:
        return 1

    excluded = set() if strict else read_excluded(repo)
    # scan() reports a prose hit as (path, line_no, line, matched_hex_run) and is what
    # write_excluded() consumes; scan_cfg() reports a config construct as
    # (path, line_no, line, mode, n_bytes). Normalise only here, so one loop can print
    # both -- the merge that added the construct rule left the two shapes unaligned,
    # which crashed --strict on its first real run.
    pending = sorted([(rel, n, line, "byte-shape", k)
                      for rel, n, line, k in hits] + list(cfg_hits),
                     key=lambda h: (h[0], h[1]))
    pending = [h for h in pending if (h[0], h[1]) not in excluded]

    if strict:
        label = "FAIL"
        unfiltered = {f for f, _, _, _, _ in pending}
        if pending:
            print(f"{label}: {len(pending)} ROM byte-dump line(s) in {len(unfiltered)} "
                  f"file(s) in the public tree", file=sys.stderr)
            for rel, n, line, mode, k in pending:
                print(f"  {rel}:{n}: {k} bytes ({mode}) :: {line.strip()[:110]}",
                      file=sys.stderr)
            return 1
        return 0

    if pending:
        print(f"WARN: {len(pending)} ROM byte-dump line(s) in the private tree "
              f"(publishable only after scrub or exclusion):", file=sys.stderr)
        for rel, n, line, mode, k in pending:
            print(f"  {rel}:{n}: {k} bytes ({mode}) :: {line.strip()[:110]}",
                  file=sys.stderr)
        return 1

    if hits + cfg_hits:
        print(f"ok: {len(hits)} ROM byte-dump line(s) by shape, all reviewed in "
              f"{EXCLUDED_PATH}; re-validate these lines before publishing",
              file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
