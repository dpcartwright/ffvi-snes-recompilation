#!/usr/bin/env python3
"""Emit the fork's module descriptor (module_v2.c) for a patched image.

  hack_module_descriptor.py --rom <patched.sfc> --out <file.c> [--id enhanced] [--prefix <p>]

A second cartridge (the Enhanced edition) joins the one executable as a second
program module, and the runtime registry can only select it when a generated
descriptor names it — the file `v2_emit` writes as `module_v2.c` through
`v2/program_emit.py`'s `emit_module_descriptor`, called here with
`program_digest`/`build_digest` empty because this tool describes the image
identity only, no manifest. That emitter is the single source of the descriptor
format; this tool does not repeat a line of it.

The image's size and SHA-256 are what the descriptor records, so both are
computed here over the file the operator supplies — the same bytes a
`--rom`-flagged generation would hash. Reading is streaming: a fixed 1 MiB
window, so a 48 MiB image never enters memory and no ROM byte is ever printed.
The digest is the whole payload; a headered `.sfc` is hashed exactly as
`load_rom` would see it, so pair this tool with the image that the generator
consumes. `--out` is required: a descriptor belongs beside a generated tree,
never dropped next to the operator's ROM. The id defaults to `enhanced` and the
prefix to the same string, which must match the `--module-prefix` used when the
Enhanced tree is generated.
"""
import argparse
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "port" / "snesrecomp" / "recompiler"))
from v2.program_emit import MODULE_DESCRIPTOR_SOURCE, emit_module_descriptor, validate_module_identity  # noqa: E402

CHUNK = 1 << 20
# Must be the same string passed as --module-prefix when the Enhanced tree is generated, or the
# descriptor names a module whose symbols the rest of the tree does not carry
# (docs/CONTENT_VARIANTS.md:29-31). The id is the obvious prefix until an ADR picks another.
DEFAULT_PREFIX = "enhanced"


def image_identity(path):
    """(size, sha256-hex) of a file, read in one MiB window."""
    digest = hashlib.sha256()
    size = 0
    with open(path, "rb") as handle:
        while True:
            block = handle.read(CHUNK)
            if not block:
                break
            size += len(block)
            digest.update(block)
    return size, digest.hexdigest()


def main(argv):
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--rom", required=True,
                        help="patched image to name (never printed or dumped)")
    parser.add_argument("--id", default="enhanced",
                        help="program-module id (default: enhanced)")
    parser.add_argument("--prefix", default=DEFAULT_PREFIX,
                        help="symbol prefix for the module's tree (default: "
                             f"{DEFAULT_PREFIX}; pass an empty value to omit "
                             "the prefix)")
    parser.add_argument("--out", required=True,
                        help=f"where to write {MODULE_DESCRIPTOR_SOURCE}")
    args = parser.parse_args(argv[1:])

    rom = Path(args.rom)
    size, digest = image_identity(rom)
    try:
        validate_module_identity(args.id, args.prefix or None)
        source = emit_module_descriptor(args.id, args.prefix or None, size, digest)
    except ValueError as exc:
        parser.error(str(exc))
    out = Path(args.out)
    out.write_text(source, encoding="utf-8")
    print(f"{out}: module {args.id!r} prefix {args.prefix!r} "
          f"rom_size={size} rom_sha256={digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
