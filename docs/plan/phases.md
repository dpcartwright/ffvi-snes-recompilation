# Phase plan

Each phase becomes one or more Spec Kit features (`specs/NNN-*/`). Every sub-phase has an
**exit gate**, and each gate is a command whose output decides whether the work is done. A phase
starts only when the previous phase's gates are green and the owner has accepted them.

**Owner decisions, 2026-12-04** (in chat; they amend the rules above):
- Phases 4 and 5 run in parallel with Phase 3, not after it. Gates are self-accepted: the runner runs the
  gate command and reports the result in `docs/status/`, and the owner can veto.
- Performance budget (3.x.c, 4.4): 60 fps, with ≤ 4 ms/frame native and ≤ 12 ms/frame for wasm in Chrome.
- Enhanced ships as the pinned SNES Advance v1.7, Regular profile (`external.pins`). No tracking of later
  releases.
- No Vanilla → Enhanced save converter (4.3): each edition keeps separate saves.
- The 5.1 edition chooser is a simple start screen of the implementer's design.
- "Complete" means Phases 3 to 5.2b. 5.3 (the web platform onboarding, which touches production) and
  Phase 6 are out of scope until the owner asks for them.

**Owner decision, 2026-12-05 (evening) — supersedes the parallelism ruling above:** **Phases 4 and 5
are paused until the Enhanced-cartridge machinery is settled by an ADR.**
(*Condition superseded 2026-12-06:* this read "until the Phase 3 zero-interpreter gate is met for
Vanilla". ADR 0031 replaced that gate with budgeted interpretation, so it no longer holds Phases 4
and 5 back; the reason below stands unchanged.) Reason: 4.1's
one-binary/two-cartridge shape now rests on framework machinery that
`external/snesrecomp/docs/CONTENT_VARIANTS.md:8-14` marks deprecated and that the desktop host never
calls, and `port/rom_identity.txt` is single-valued, so Enhanced cannot boot at all today
(`docs/status/2026-12-05-phase4-readiness.md`) — while cheap Vanilla coverage wins are still landing.
The identity slice already merged (`tools/authority_to_layout.py`, `tools/hack_module_descriptor.py`,
`tools/tests/test_phase4_identity.py`) is kept and is useful under either resolution. The open
question — one executable with a start-screen chooser (ADR 0002) versus two separately-built
cartridges — must be settled by an ADR **before Phase 4 restarts**.

## Phase 0 — Foundations (days)
| # | Sub-phase | Exit gate |
|---|---|---|
| 0.1 | Repo, constitution (`/speckit.constitution`), the contribution rulebook, `external.pins`, `check-no-rom.sh` in CI | CI green on an empty tree; `specify check` passes |
| 0.2 | ✅ 2026-12-01 (doc 04). ROM intake: owner supplies the vanilla ROM and the hack patch; strip the copier header; record SHA-256 for vanilla, patch and patched ROM; identify the revision (1.0/1.1), the mapper and size of each (internal header at `$FFC0`), and the patch format | `tools/rom-intake.sh` prints hashes and mapper details matching `external.pins` |
| 0.3 | ✅ 2026-12-01: both HiROM, 4 MiB max — no ADR needed (doc 04). **Mapper decision**: if the patched ROM is HiROM ≤ 4 MiB, carry on. If ExHiROM, write an ADR choosing between (a) adding ExHiROM to our snesrecomp fork and (b) staying vanilla-only until later | ADR accepted |
| 0.4 | Toolchain: cc65 (ca65/ld65), Python 3.11+, CMake/Ninja, SDL3, emsdk (same version as the web platform), a libretro bsnes core for snesref, Mesen2 for debugging | `tools/doctor.sh` all green |

## Phase 1 — Authority (1–2 weeks)
| # | Sub-phase | Exit gate |
|---|---|---|
| 1.1 | ✅ 2026-12-01 (`tools/build-ff6.sh`, Python 3.12 required). Fetch everything8215/ff6 at a pinned commit into `external/` and build it against the owner's ROM | assembled ROM `cmp`-identical to vanilla |
| 1.2 | ✅ 2026-12-01: `tools/export_ca65_authority.py`, 109,481 insns, 98.9% of bytes classified, accepted by `ingest_disassembly_authority.py`. **ca65 authority exporter** (`.dbg` → snesrecomp authority JSON) in our fork | the exporter round-trips: every code byte is classified and the classification matches the assembled image |
| 1.3 | ✅ 2026-12-01: 2,436 JSR/JSL entry points (2,405 named), behaviour-neutral (2,614 frames WRAM-identical). Import symbols from the disassembly into `symbols.toml` (names only, `emit=false`) | regen succeeds; symbol count reported |
| 1.4 | Hack delta map: diff vanilla against patched; list changed and added ranges; note the code/data guesses | `docs/research/` note listing ranges with the counts |

## Phase 2 — Vanilla boots (1–2 weeks)
| # | Sub-phase | Exit gate |
|---|---|---|
| 2.1 | Scaffold the game project with `tools/new_project` against the fork; seed RESET/NMI/IRQ entries | builds natively |
| 2.2 | Run interpreter-first (LLE everything) to the title screen and the opening (Narshe) | snesref framebuffer matches for N frames of the intro |
| 2.3 | Replay harness: deterministic input replay (our own recordings plus TAS movies converted where usable); save-state checkpoints at story beats | replay of the first 10 minutes matches the oracle framebuffer and RAM hashes |
| 2.4 | ✅ 2026-12-03 (`port/src/game_rtl.c`: builtin variant `vanilla` on the framework's content-variant engine; replay and coverage unchanged). **Edition seam, stubbed (ADR 0002).** The host resolves an edition before booting the guest (`FF3_EDITION=vanilla\|enhanced`, default `vanilla`; a `--edition` flag comes with the 5.1 chooser, since the host's argument parser is the framework's) and hands the runtime one cartridge: ROM image, generated code, save namespace. Only Vanilla exists yet; until Phase 4.1 exists, asking for Enhanced logs that it isn't built yet and boots Vanilla | `--edition vanilla` boots as today; `--edition enhanced` logs the not-built-yet fallback and boots Vanilla; saves land in the per-edition location |

## Phase 3 — AOT coverage, bank by bank (months; the long pole)
Order chosen by ease and how much of play time each covers: field/event engine → menus → battle →
battle animations/effects → world map (Mode 7) → cutscenes/ending. For each bank:
| # | Sub-phase | Exit gate |
|---|---|---|
| 3.x.a | Discover, then mark dispatch tables (event opcodes, battle commands, menu states) | analyzer reports 0 unresolved dispatch for the bank, or listed exceptions with a reason |
| 3.x.b | Promote functions to AOT (`emit=true`) | co-sim: no divergence across the replay corpus for that bank's scenes |
| 3.x.c | Performance check: frame time native and wasm | budget met: ≤ 4 ms/frame native, ≤ 12 ms/frame wasm (owner decisions above) |
Phase 3 is gated on Vanilla; Enhanced repeats these gates in Phase 4.4.
Overall exit: replay of a full playthrough (TAS-derived or recorded) with zero co-sim divergences,
a snesref match at the checkpoints, **the frame budget met (3.x.c), and the interpreted set confined
to the documented raster-admission list with its share reported per build** (ADR 0031). All game code
runs as AOT-compiled native C except that documented set. The interpreter runs the list and nothing
else; any interpreted instruction off the list is a bug to fix. **Zero interpreted remains the
aspirational end state** — reported, pursued opportunistically, not gating (ADR 0031, owner
2026-12-06).

## Phase 4 — The Enhanced edition: SNES Advance hack as an optional choice (weeks to months: delta
measured 2026-12-05 at 241,517 changed + 217,464 new bytes — `docs/status/2026-12-05-phase4-readiness.md`,
which supersedes doc 04's ~254 KB and records that the framework now deprecates ROM-hack recompilation)

The hack never replaces Vanilla. The final version offers both, chosen when play starts (ADR 0002).
Vanilla's gates must stay green throughout this phase.
| # | Sub-phase | Exit gate |
|---|---|---|
| 4.1 | Enhanced cartridge, **built in**: the build applies the patch, verifies it once against `external.pins`, recompiles, and embeds Enhanced's code plus its data delta against vanilla in the binary (no runtime patch file or hash check); second generated-code set in its own namespace (per-edition symbol prefix and dispatch tables), sharing the vanilla config and rebasing unchanged symbols onto the patched layout; **both editions linked into one binary** | one binary boots Vanilla and, with `--edition enhanced`, Enhanced to the title, with no patch file present at runtime; a wrong patch fails the build, never the player's session |
| 4.2 | Analyse the new code (Dragon's Den, Soul Shrine, the esper quests, the bug fixes) | dispatch resolved; co-sim clean on replays that visit the new content |
| 4.3 | Saves per edition: confirm the Enhanced SRAM layout; separate save files and identities; no Vanilla → Enhanced converter (owner, 2026-12-04) | each edition's saves round-trip; a Vanilla save never appears in an Enhanced session or the reverse |
| 4.4 | Per-edition gates: replay corpus, co-sim, the raster-admission list and the frame budget for Enhanced, with Vanilla's rerun unchanged | both editions pass their Phase 3 gates from the same build |

## Phase 5 — Host, WASM and platform (weeks)
| # | Sub-phase | Exit gate |
|---|---|---|
| 5.1 | Native SDL host (fork's launcher), **with the edition chooser** replacing the Phase 2.4 stub: a start screen before the guest boots, always offering both Vanilla and Enhanced; loading a save starts that save's edition | playable natively; both editions selectable from the start screen of one build |
| 5.2 | wasm build, reusing the web platform's toolchain and presenter | **native ↔ wasm bit-identical** state and pixel hashes over the replay corpus (the web platform's ADR 0007 gate) |
| 5.2b | **Multi-architecture gate**: the same generated C builds for x86 (native), ARM64 (cross-compiled, run under qemu-user or on an ARM host) and wasm32 | identical per-frame state and pixel hashes on all three over the replay corpus |
| 5.3 | Optional: onboard as a title in the web platform through its manifest (ADR 0008), as **two cartridges of one title** (Vanilla, Enhanced): the lobby offers the edition choice, and rooms and saves are per edition | that repo's onboarding/determinism gate passes for each edition |

## Phase 6 — Host improvements and readable code (open-ended)
These are host-side options that apply to **either** edition and never change guest state. They are
separate from the Enhanced edition, which is a content choice (ADR 0002).
- 6.1 Hand-written C (or Rust) replacements through `hle_func` for hot or interesting code: battle formulas, the event interpreter, the menu. Each replacement must keep co-sim clean.
- 6.2 GPU renderer: PPU layer extraction → OpenGL/WebGL2 compositing, widescreen, HD Mode 7 world map.
- 6.3 Optional Rust host over FFI.
- 6.4 Optional: statically recompile the SPC700 sound driver (the game's second CPU) to C as well, so
  that the only remaining models are fixed-function chips (PPU, S-DSP, DMA). Owner decision.

## Risks (tracked in the specs)
1. The hack is ExHiROM (Phase 0.3).
2. Dispatch-heavy engines (event and animation script interpreters) leave much code LLE-only. Not a correctness problem, but a performance and readability one.
3. HDMA- and IRQ-timing-sensitive effects (battle intros, Mode 7 transitions) need timing that is exact to the scanline. Rely on the framework's scheduler and catch problems with snesref.
4. The hack is AI-assisted and still in progress upstream; we ship the pinned v1.7 (`external.pins`). Its own bugs will look like ours, so always reproduce in the oracle emulator first.
5. The framework is beta. Pin it and import changes deliberately (the web platform `docs/framework-import.md`).
6. Licences: PolyForm-NC (framework) plus GPL-3 (disassembly, reference only). Repo private, no ROM or generated code committed.
7. Two editions in one binary roughly double generated code, build time and binary size (wasm download
   included). Measure at Phase 4.1; if wasm size is a problem, load the Enhanced code as a second module on
   demand behind the same edition seam rather than splitting the product (ADR 0002).

## Final version (definition)
One build per target architecture (x86, ARM64, wasm32) that starts with a choice of **Vanilla** or
**Enhanced** (always available: Enhanced is built in, with no runtime patch or ROM matching), runs either edition fully AOT-compiled, and
keeps each edition's saves separate. Both editions pass every gate above.

