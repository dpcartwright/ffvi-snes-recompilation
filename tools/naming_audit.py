#!/usr/bin/env python3
"""Name<->program audit (docs/research/04 "Adopt first" #2 / A16).

    naming_audit.py [--symbols port/recomp/symbols.toml]
                    [--manifest port/src/gen/program_manifest.json]

Checks every [[func]]/[[symbol]] record in symbols.toml against the generated
overlay manifest, using the same helpers as the gen.lock naming keys:

  - `how ∈ {jump, table}` must have an entry fact for its address in the overlay
    (a root, a node key, or a demand target in program_manifest.json);
  - `confidence = "placeholder"` must name itself `sub_<6 hex>` matching addr+bank
    (framework vectors I_RESET|... excepted, as check-no-rom.sh does);
  - `how`/`confidence`/`kind` must be closed-vocabulary values, and
    `confidence = "proven"` requires at least one `evidence` token.

Failures are reported one issue per line in OoT's sentence pattern:
  "record <name> @ $BBAAAA is `how = <v>` but the generated program has no entry
  fact at that address in program_manifest.json; were they renamed and the generated
  program not regenerated? (or is the lock out of date?)"

Exit codes follow the tools/directives-check.sh convention:
  0 every checked record passes,
  1 at least one record fails,
  2 usage error or a missing/unreadable input.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import naming_provenance as np

ROOT = Path(__file__).resolve().parent.parent


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter,
                                epilog=__doc__)
    p.add_argument("--symbols", default=str(ROOT / "port/recomp/symbols.toml"), type=Path,
                   help="committed symbol table (default: port/recomp/symbols.toml)")
    p.add_argument("--manifest", default=str(ROOT / "port/src/gen/program_manifest.json"),
                   type=Path, help="generated overlay manifest (default: port/src/gen/...)")
    args = p.parse_args(argv)

    if not args.symbols.is_file():
        print("naming-audit: no symbols file: %s (exit 2)" % args.symbols, file=sys.stderr)
        return 2
    if not args.manifest.is_file():
        print("naming-audit: no overlay manifest: %s (exit 2)" % args.manifest, file=sys.stderr)
        return 2

    try:
        doc = np.load_symbols_doc(args.symbols)
        overlay = np.load_overlay_doc(args.manifest)
    except Exception as exc:  # tomllib/json parse failure
        print("naming-audit: could not parse an input: %s" % exc, file=sys.stderr)
        return 2

    failures, checked = np.audit_symbols(doc, overlay)

    for issue in failures:
        print("FAIL %s" % issue)

    if failures:
        print("naming-audit: %d record(s) failed of %d checked — the name<->program "
              "audit does NOT pass" % (len(failures), checked))
        return 1

    print("naming-audit: %d record(s) checked, none failed — every jump/table record has an "
          "overlay entry fact and every placeholder name is sub_<6 hex>" % checked)
    return 0


if __name__ == "__main__":
    sys.exit(main())
