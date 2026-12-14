# Reviews: snesrecomp MR 7 and MR 8 (other project's) — from the FF6 project, 2026-12-03

## MR 7 `tests: skip the RTL unit sections when SDL is absent` (`b43de2d`) — approve
Ran `tests/run_c_tests.sh` on the MR head on a host without SDL2 dev headers: exit 0, 56/56 banners,
both formerly-aborting sections (`audio delivery + console reset`, `DMA snapshot layouts`) print
their skip line, 0 FAIL lines. Main on the same host: exit 1 at 54/56.

## MR 8 `ci: run both test families on main and every MR` (`80c3b75`) — approve
- Installs `libsdl2-dev` (so CI expects 56/56 real runs, not skips) and initialises submodules with
  `git submodule update --init --recursive`. All six submodule URLs are public GitHub repositories;
  anonymous `git ls-remote` succeeds for each, so the default job token needs no extra access.
- `tools/ci_failure_set.py` verified on two real harness logs: the complete MR 7 run reads
  `OK: all 56 banners observed (8 skipped, named above)`, exit 0; an aborted run reads
  `ABORTED after 54/56 banners; missing ...`, exit 1; an unreadable log exits 1.
- Not verifiable here: the pipeline itself (no runner). The author reports the repository lint API
  accepts the file.
