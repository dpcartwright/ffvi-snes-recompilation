# rom/

Put your own cartridge image here. Nothing in this directory except this README
is ever committed.

| File | What | Size | SHA-256 |
|---|---|---|---|
| your image, e.g. `Final Fantasy III (USA) (Rev 1).sfc` | the US cartridge, revision 1 (v1.1), HiROM | 3,145,728 bytes headerless (3,146,240 with a copier header) | `10eccc5d2fab81346dd759f6be478dcb682eef981e8d3d662da176e1f9a996bc` (headerless) |

The headerless image's CRC32 is `c0fa0464`, its SHA-1
`057ada1c641e3e0b3ca34e6e4f4eb1b05a87143a` and its MD5
`544311e104805e926083acf29ec664da` (`port/rom_identity.txt`, the file the build
and `port/tools/regen.sh` read).

The tools expect the working image at `vanilla/ff3_us_v1.1.sfc` (ignored by
git). This repository has no intake script, so strip a copier header if there is
one and check the digest yourself:

    mkdir -p vanilla
    f="rom/<your image>"
    if [ "$(stat -c %s "$f")" -eq 3146240 ]; then tail -c +513 "$f" > vanilla/ff3_us_v1.1.sfc; else cp "$f" vanilla/ff3_us_v1.1.sfc; fi
    sha256sum vanilla/ff3_us_v1.1.sfc    # must print 10eccc5d…a996bc

Other revisions are not supported: the recompiler and the built program both
refuse them.

`external.pins` and `port/rom_identity.txt` also record digests for a second,
patched edition that the development tree experiments with. It is outside this
release, and nothing here documents or supports it.
