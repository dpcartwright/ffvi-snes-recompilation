#!/usr/bin/env python3
"""Convert an authority-v1 JSON into the disassembly layout the port consumes.

  authority_to_layout.py <authority.json> <out-layout.json>

`authority/snes_advance_v1.7.authority.json` records the disassembly facts —
instructions with their bytes, data regions, entries, dispatches — bound to one
ROM by `rom_sha256`. The port's launcher never reads that file directly:
`port/snesrecomp/tools/disassembly_layout.py` expects a `disassembly-layout.json`
beside the bank configs, and `ingest_disassembly_authority.py` (which it calls
through `configured_authority`) rejects a `rom_sha256` mismatch before anything
else. This tool is the bridge: it rewrites the authority into exactly the
`SCHEMA = "snesrecomp disassembly layout v1"` shape that module's
`export_layout`/`materialize` parse, so the shipped authority finally has a
consumer.

It is a pure format translation: the layout carries the identity and the
boundary data, never the ROM. An `entries`/`data_regions`/`dispatches` list the
authority lacks is emitted as the empty list, like the upstream exporter does.
The `instructions` entries are the only facts that must be present, so the
authority's instruction list is what the summary below counts.
"""
import argparse
import json
import sys
from pathlib import Path

SCHEMA = "snesrecomp disassembly authority v1"
LAYOUT_SCHEMA = "snesrecomp disassembly layout v1"


def to_layout(authority):
    """The `disassembly-layout.json` shape `disassembly_layout.py` parses.

    Mirrors `export_layout` there (keys, order, and the `probe_entry_modes`
    boolean), and raises for an authority the ingest tool would refuse.
    """
    if not isinstance(authority, dict):
        raise ValueError("authority must be a JSON object")
    if authority.get("schema") != SCHEMA:
        raise ValueError(f"unsupported authority schema "
                         f"{authority.get('schema')!r}")
    if not isinstance(authority.get("rom_sha256"), str):
        raise ValueError("authority needs a rom_sha256 string")
    return {
        "schema": LAYOUT_SCHEMA,
        "rom_sha256": authority["rom_sha256"],
        "provenance": authority.get("provenance", {}),
        "probe_entry_modes": True,
        "instructions": [[item["pc24"], len(bytes.fromhex(item["bytes"]))]
                         for item in authority["instructions"]],
        "entries": authority.get("entries", []),
        "data_regions": authority.get("data_regions", []),
        "dispatches": authority.get("dispatches", []),
    }


def main(argv):
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("authority", help="authority-v1 JSON to read")
    parser.add_argument("out", help="disassembly-layout.json to write")
    args = parser.parse_args(argv[1:])
    authority = json.loads(Path(args.authority).read_text(encoding="utf-8"))
    layout = to_layout(authority)
    Path(args.out).write_text(
        json.dumps(layout, indent=2) + "\n", encoding="utf-8")
    print(f"{args.out}: {len(layout['instructions'])} instructions, "
          f"{len(layout['data_regions'])} data regions, "
          f"{len(layout['entries'])} entries, "
          f"{len(layout['dispatches'])} dispatches, "
          f"rom_sha256={layout['rom_sha256']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
