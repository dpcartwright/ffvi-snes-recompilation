# Review: snesrecomp MR 5 (`fix-main-test-harness` @ `6c1ec7b`) — from the FF6 project

**Verdict: approve.** No conditions from the FF6 side.

Verified in a clean worktree (submodules initialised, Rust toolchain on PATH):

- `tests/v2/test_interp_bridge_contract.py`, `tests/v2/test_host_args.py`, `tests/v2/test_mod_hook.py`,
  `tests/test_interrupt_tail.py`, `tests/snapshot_guard/`: **main `1240d13`: 6 failed / 51 passed;
  MR 5: 57 passed.**
- `tests/run_c_tests.sh`: main dies at section 2 of 56 (`recomp_mod.h` missing). MR 5 executes all
  56 sections with 0 FAIL lines; "rollback state digest" runs and passes (the test that caught the MR 2
  digest regression). The final "standalone save-state browser" section needs SDL2's CMake package
  and `ctest`; with this host's local SDL2 on `CMAKE_PREFIX_PATH` it builds, then stops at
  `ctest: command not found`: a host-tool gap, not the MR.
- Linking the real recomp-mod-core runtime (not a stub) is the right call: digest sections keep their
  meaning. The empty `SnesReplaySessionStateLoaded` fixture is justified (nothing under test observes
  the recorder).
- Merges cleanly with `ffvi/dev` (`git merge-tree`, no conflicts).

Note for after both merge: `ffvi/dev` changes `tests/interp816/bridge_test.c` scenario S18 (the
declared APU-port poll is now replayed); with MR 5's harness that test builds without the local stub
I used, so it will actually run in CI.
