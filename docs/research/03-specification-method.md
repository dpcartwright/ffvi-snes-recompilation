# 03 — How this project is specified and run by agents

## Method: Spec Kit, as used in a sibling hosting project
Spec Kit (`specify` 1.3.2) is already in use in
a sibling hosting project. Using the same method here gives one convention:

1. `/speckit.constitution`: non-negotiables (see below).
2. Per feature (= one phase or sub-phase group): `/speckit.specify` → `/speckit.clarify` →
   `/speckit.plan` → `/speckit.checklist` → `/speckit.tasks` → `/speckit.analyze` →
   `/speckit.implement` → `/speckit.converge`.
3. `docs/research/NN-*.md` holds evidence (one question per file, cited). `docs/decisions/NNNN-*.md` holds ADRs, which
   are normative once accepted by the project.

## Constitution (to be ratified in Phase 0.1)
1. **The ROM is the correctness model.** Generated or hand-written code is right only when the
   co-sim and oracle gates say so.
2. **No ROM, patch, extracted asset or generated game code in git.** `tools/check-no-rom.sh`
   runs in CI.
3. **Gates are executable.** "Done" means a named gate command passed and its output is linked.
   A worker's claim of green is never accepted.
4. **Pin everything:** framework commit, disassembly commit, ROM/patch hashes, toolchain versions.
5. **Interpreter-first, AOT by promotion, HLE by replacement.** Nothing reachable is ever a hole.
6. **Native and wasm build from the same C** and must hash identically.
7. **Cited claims only** in docs; mark the rest `[UNVERIFIED]`.

## Agentic practices adopted
- **Small, verifiable tasks.** Each task in `tasks.md` names its gate and the files it touches.
- **One executor per feature, parallel only across independent banks.** Use git worktrees
  (`.worktrees/<feature>` inside this repo, git-ignored, so everything stays in this project folder) for parallel subagents. Workers produce
  proposals (JSON or patches), never commits.
- **Context hygiene.** Point at the minimum reading set. Long material goes to
  a file, not into the prompt. Status notes live in `docs/status/YYYY-MM-DD-*.md` so a fresh
  session can resume.
- **Divergence-driven development.** The co-sim's first divergence *is* the next task. Fix the
  root cause, add the replay segment to the corpus, then move on.
- **Review discipline.** Review every diff from a worker and rerun the gate itself.
  Run `/code-review` on framework-fork changes before they are imported.
- **Commit and push only when asked** (hard rule).
