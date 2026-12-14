# 09 — Related projects reviewed (2026-12-03)

| Repo | What it is | Licence | Usable for us? |
|---|---|---|---|
| [everything8215/ff6](https://github.com/everything8215/ff6) | ca65 disassembly of FF6 | GPL-3 | **Already used**: our authority source (Phase 1). Upstream HEAD is still `8130132` (2026-09-14), the commit we pin; nothing new to pull. |
| [aitorcachero/FF-VI-Recomp](https://github.com/aitorcachero/FF-VI-Recomp) | snesrecomp-based FF6 port for Windows x64, with a launcher (widescreen 16:9/16:10, presets, 48 kHz audio, gamepads, quick-save/rewind) | PolyForm Noncommercial 1.0.0 | **Ideas only, no code.** It is the new-project scaffold running LLE-first: `recomp/bank00.cfg` force-LLEs both vectors and `symbols.toml` has two entries, so the game runs in the interpreter despite the "complete static recompilation" README. It targets a different ROM (Spanish, CRC `62332039`). Its framework pin `5ac4b98` (2026-10-27) is an ancestor of our base `f970cbf`. Its framework patch touches only desktop host files (display-aspect presets incl. Steam Deck 16:10, a frame-pacing jitter margin, Android storage paths). Worth revisiting for Phase 5 host presentation; the licence rules out copying code into this project. |
| [mekeninzo-ug/FF6_Remake](https://github.com/mekeninzo-ug/FF6_Remake) | Hand-written Rust reimplementation ("native reconstruction") targeting the Ted Woolsey Uncensored Edition 3.07 + bug-fix ROM | none (all rights reserved) | **No.** Different approach (re-implementation, not recompilation), different ROM, early (Narshe opening; battles/menus/event engine incomplete), not yet compared against an emulator. No licence, so no reuse. It commits release binaries; not run. |

Conclusion: nothing replaces or accelerates the recompilation work. FF-VI-Recomp is a useful
checklist for Phase 5 desktop polish (aspect presets, gamepad hot-plug, audio rate), to be
implemented independently.
