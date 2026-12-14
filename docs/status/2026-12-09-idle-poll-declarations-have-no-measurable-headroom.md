# The idle-poll declarations have no measurable headroom, and the cap binds exactly at the loop heads

Status: negative result, 2026-12-09. Deliverable: `build/idle-poll/REPORT.md` plus `runs/*` (raw logs) and
`records/*` (ladder, identity). Tracked tree left as found.

## What was asked

Whether the committed idle-poll declared set (6 PCs, `game_rtl.c:227-233`) is incomplete at the adjacent PCs of
the WaitVblank loops, whether declaring them cuts the interpreted share with `of` unchanged, and whether the
8-slot cap is binding.

## Verdict: no, no, and binding only for the loop heads

- **Candidate C** (`0xC00568` + `0xC11A28`, the loop-internal poll PCs): **no measurable effect**. Measured
  against a byte-identical baseline at the same program (`b89264651981…`, 4360 nodes) with pinned binaries
  (`exe-base 0b35dcd87bae…`, `exe-new e2c76c032858…`); every correctly-paired window — both sides reaching the
  same guest frame, `f=212` and `f=33125` at their offsets — is **byte-identical** in `insns`, `cycles` and `of`.
- **57 apparently-`of`-shifting windows were the harness's own fault**: 122 concurrent processes with a 750 s
  timeout truncating the compared arms independently — host saturation, not a pace change. Strict pairing
  retracted them and the report says so loudly.
- **How much the existing set is worth**: with declarations off (`noip`), the same movie shows ~**4.82 %**
  versus ~**3.59 %** with them — about **1.2 points** of the whole share rides on the committed 6-PC set.
- **Candidate D** (`0xC00564`/`0xC11A24`, the loop heads): **unmeasured** — windows timed out, and the 8-slot
  cap (`interp_bridge.c:246`, `kInterpIdlePollSlots`) refuses a 9th/10th declaration. Raising it edits the
  vendored fork, outside a host-side-only brief. Disclosed, not claimed.

## Why this matters beyond the negative

Candidate C's byte-identical result is **independent confirmation, from a second instrument**, of the bridge
reading: declaring these PCs changes nothing because the replay cannot fire for a compiled-entry lap at all.
Two instruments — a static read of the replay path and a paired measurement — now agree.

**Provenance, stated exactly**: the paired result is a **host-vs-host replay comparison**, not a co-sim. The
binaries used (`exe-base`, `exe-new`, and the shared `port/build/FinalFantasyIiiSNESRecomp`) are
**`SNES_COSIM=OFF`**, and the formal co-sim gate (`tools/cosim.sh`) was **not run** on this lever by anyone.
The byte-equal replays are the gate evidence that exists; they must never be cited as a cosim PASS.

**Two readings predict the same flat result, which is worth knowing before it arrives**: (a) the replay never
fires for a compiled-entry lap; (b) the replay cycle does not include the `0568`/`1A28` arm at all — the
recorded stable snapshot pair for a WaitVblank wait holds the `0566`/`1A26` arm. So a flat 885k result closes
the exit-side declaration twice over. If the full-corpus run instead **moves** `of`, the first place to look is
whether some long wait's capture contains a cycle snapshot *at the exit PC* — not the pace class.

It also **predicts flat** for the two-leg `FF3_IDLE_POLL_C` 885k run in flight. That run was
dispatched with a pre-registered rule making a flat result a result; it will close the exit-side declaration at
885k with evidence rather than extrapolation. If it instead moves, the per-window and aggregate results
disagree and that disagreement is the finding.

**Recommendation recorded: commit nothing.** This is a negative result, unpaddec, and the tree is as found.
