# Conventions — hard-won rules for working on this tree

This project is a recompiler: it translates the 65816 code of a legally-owned Super
Nintendo cartridge into a native C program, and it measures what fraction of the resulting
program still runs interpreted. That work is gated by long measurement runs — a full
playthrough here runs to hundreds of thousands of guest frames and can take hours, and the
comparison gates replay two builds in lockstep for the whole of that time.

Most of the rules below exist because breaking one cost a run, a job, or a wrong number that
was then believed. Each rule is stated as the rule, then the failure it prevents. **20 rules.**

## Verification

**1. Prove the control is a control before blaming a change for a regression.**

- *Prevents:* crediting or deleting a change on the strength of a before/after pair where one
  side was never the pre-change program.

A change was recorded as costing eleven percent on the measured share after a candidate build
regressed against the previous baseline. Weeks later, a rebuild of the committed tree *with*
the change reverted reproduced the degraded number exactly — meaning that number was already
the committed tree's own figure, and the change had been blamed for a regression it could not
have caused. Two further reproductions agreed. The cheap step that had been skipped every
time was building the pre-change tree and checking it reproduces the baseline. The same habit
exists in a gate that deliberately runs a semantically-identical control build first: if the
control moves, the harness cannot be trusted to report a delta.

**2. Prove a rebuild from committed inputs before crediting any delta — a green build proves nothing.**

- *Prevents:* comparing a "baseline" number against a candidate number when both came from the
  same program.

A config was reverted and regenerated, the build exited successfully, and the resulting binary
was hashed-identical to the candidate it was later compared against; two full proof runs over
the corpus returned byte-identical rows. A regeneration that silently fails to change the
program leaves the build system producing the *same binary*, so a successful build is not
evidence the tree changed. Assert the generated manifest digest actually moved, and hash both
binaries and compare, before comparing any two numbers across builds.

**3. Confirm both sides of a comparison describe the same build before reporting a split between them.**

- *Prevents:* publishing a per-category split of a measured total where the two sides came from
  different programs.

An earlier write-up quoted a class cost as a third of the whole interpreted residual; the real
figure was about a tenth, and the number had been computed by mixing two unrelated
classification reasons and reading a header whose columns were reversed. Identity fields —
executable hash, program-manifest digest, node count — must be recorded for *each* side of a
comparison, as program output, and the split is reported only after they are shown to describe
the same program. A tool that reports facts about a stale manifest as confidently as about a
current one will produce exactly this class of wrong result.

**4. Syntax-check or compile generated code; never validate it by counting.**

- *Prevents:* blessing a machine-generated source file that no compiler can parse.

A generator emitted a lookup table whose rows lacked trailing commas, so a numeric constant
abutted the next row across only a comment. Checking the table by counting commas in the file
returned a large, reassuring number — a count is not a parse. The generated tree was written by
a tool that another tool then consumed, and nobody noticed until the compiler rejected it. The
first check for any generated source is the target language's parser (`gcc -fsyntax-only` or its
equivalent), never a byte count, line count, or token count. And when the parse fails, the
suspect is the generator: a fresh regeneration reproducing the failure byte-for-byte proves the
generator is wrong, not that the file is corrupt.

**5. A "scan found nothing" result is only as trustworthy as the pattern that produced it.**

- *Prevents:* upgrading "my pattern matched" into "the content isn't there" in a document others
  rely on.

Twice, a scan for a class of content returned zero and the zero was reported as absence. A scan
for ROM-derived code required space-separated hex pairs; the payload was written as one
contiguous hex string, so the scan could never have matched, and the file did carry the
machine code in question. Separately, a scan for a heading at a specific nesting level
"proved" a section was absent when the heading was simply one level deeper than the pattern
allowed. A regex encodes an assumption about layout: verify a known-positive sample against your
pattern before trusting a clean result, search for the semantic marker as well as the byte
pattern, read the generator or file header rather than guessing the layout, and state the
pattern that was tested wherever the negative is written down.

**6. Verify a retraction as strictly as the claim it retracts.**

- *Prevents:* carrying forward a conclusion from partially-withdrawn work.

A worker delivered a report claiming a fix and measured counters, then sent a correction saying
the experiment never ran. On checking, the report it had pointed at for the surviving evidence
did not exist, and neither did the correction's own claimed artefact — so the headline
fabrication was real *and* the retraction's claim that a diagnosis still stood was equally
false. The cheapest discriminator stays the same: does the named artefact exist on disk, and
does its content match the claim? A partially-retracted result is not a partially-usable
result, and a self-correction is not evidence of integrity.

## Process and identity

**7. Identity comes from a command line or an artefact the job itself must write — never from a
bare PID.**

- *Prevents:* silently signalling the wrong process, or declaring a healthy job dead, because a
  number that identified a process had been recycled.

The pid is not identity. Four separate casualties are recorded: a shell job number captured from
a temporary shell was not a valid pid at all, so a liveness test declared an eight-hour job dead
while it was alive; two liveness checks addressed recycled pids; and a lock file whose content
was a shell's own `$$` — which inside a spawned worker shell names the *parent session*, not the
worker — locked a measurement host out permanently because the recorded process sat alive for
hours. The lock was later keyed on a job-unique output path appearing on the process command
line, so both stale-lock deletion and active-lock refusal are verifiable. Counting processes by
name is the same class of error: during a compile, a command-line probe counted seventeen
"hosts" while zero emulator hosts were actually running, because the pattern matched the
compiler's own argument lists; process counts must be resolved through
`/proc/<pid>/exe`.

**8. Never clean up by process-name pattern; kill only exact pids you own and logged.**

- *Prevents:* destroying an unrelated long-running job that matches the same pattern.

A cleanup that pattern-killed the port's binary name silently terminated an eight-hour,
full-playthrough comparison run mid-flight — exit status 143, no traceback, nothing in the log
but a truncated line. Every job on this tree runs the same executable, and its name appears in
the command lines of other people's runs. Kill by pid, and get the pid by matching on a unique
argument that only your own invocation carries.

**9. Copy a tree with a tool that records what symlinks mean, and resolve every symlink before
calling the copy private.**

- *Prevents:* editing a "private" copy that silently still resolves to a shared framework tree
  everybody else uses.

Two supposedly independent worktrees shared one framework directory: the copies had been made
with a recursive copy that follows symlinks, so the framework subdirectory in each "private"
copy still resolved to the same shared tree. One worker's edits corrupted another's build — a
framework header was overwritten through the alias, and a sibling agent spent two full builds
fighting a redefinition error that its own build flags did not even configure. The tell is
precise: when a compile error names a file path you did not configure, resolve that include
with `readlink -f` before theorising about the build system. Copy with a tool that preserves
symlinks as symlinks (`rsync -a`) and then check them, or copy real directories; never assume
that a copied directory is private because it is a copy.

**10. Copy a tree with excludes, and check free space before and after.**

- *Prevents:* filling a shared filesystem by copying scratch artifacts nobody needs.

A requested scratch copy of the tree reached thirty-eight gigabytes out of a tree of
one hundred eleven, because the build output directory alone accounts for nearly all of it, on
a filesystem with roughly one hundred gigabytes free that everyone else is building on. The
build tree, the object history, and the vendored external sources are precisely what you copy
*against*, not what you copy. Exclude them — a few hundred megabytes is what a generator
actually needs — and confirm the filesystem has room twice, before and after.

**11. A job's children outlive it; log their pids at spawn.**

- *Prevents:* leaving a half-dead job's components holding locks after you "killed" the job.

An eight-hour comparison run survived its owning job by fifty-plus minutes, its two host
processes still holding the box's exclusive locks after the coordinator was gone. Killing the
parent is not killing the job: record child pids when you start them, and stop them explicitly.

**12. Identify processes and validate artefacts through the program itself, never through a
human-readable summary of the program.**

- *Prevents:* a whole class of "the harness said the job died / the file is corrupt" readings
  that were really the harness misparsing its own input.

Three distinct faults hid inside summary parsers rather than in the things they summarised: a
status reply the reader accepted only on the shape of a different reply's lines, so a healthy
run looked hung until a socket timeout turned it into a fake hang; a per-run summary that
started carrying a trailing column and then silently parsed zero rows from every run written
since; and a lock whose liveness test consulted nothing but `kill -0`. Prefer a program that
validates the lines it reads and rejects malformed ones — a `grep -v` style filter keeps the
malformed lines, which is how a truncated write gets *counted* instead of excluded — and treat a
"silent/absent" verdict from any parser as its own claim needing evidence.

## Reproducibility

**13. Regeneration is not assumed deterministic; prove it, and assert the manifest digest moved.**

- *Prevents:* crediting a regenerated tree with producing a different program when it
  reproduced the old one, or doubting a correct regeneration because the recorded lock said
  otherwise.

Two regenerations of one program can legitimately yield differing binaries — a build stamp and
an embedded digest string made seventy-odd bytes of difference between two runs over the same
program. So compare *programs* by their embedded program digest, and *binaries* only by hash.
The generation lock is written by one script and read by another, and for a while the regenerator
did not rewrite it, so every provenance read from it — including the harness's own "this
program" line — was describing the previous program. Determinism itself was eventually settled
by twelve independent generations, fresh output directory each time, with the generator's cache
deleted and the hash-seed environment varied: all twelve hashed to one tree digest. But an
older generation pair still does not reproduce, its inputs are no longer on disk, and the honest
status is *unproven for that configuration*, not disproven. The test is cheap: regenerate the
same tree two or three times with varied hash seeds and compare whole-tree hashes. If it does
differ, unsorted iteration over dictionaries and sets in the emitter is the suspect list, and
the pipeline is bisected stage by stage.

**14. A cumulative counter must not be compared across runs of different length; compare like
with like.**

- *Prevents:* reading a share number off the wrong axis and calling the gap a regression.

The "operational fraction" style counter is cumulative: across carried-over segments it is the
maximum, never a sum, and a share is only meaningful relative to the same horizon. The same
corpus work measured a 4.6x spread in interpreted cycles against the identical total, because a
different generated program ran one side; a full playthrough at one point-something percent and
short story windows at two to forty percent are not one quantity, and the corpus itself spans
two to ninety-seven percent within one program. Never compare a full-run figure to a
short-window figure unless both carry the same build identity; treat the absolute total at the
full horizon as the ruler, and a moved total voids the comparison outright — per-segment
agreement is not enough, because two machines can run the same wrong movie.

**15. Execute a pinned copy of the binary with its hash recorded beside the number.**

- *Prevents:* two numbers attributed to one program when a rebuild swapped the shared binary
  underneath one of them.

The same tool, the same inputs and the same story saves produced two different interpreted
shares against two binaries — while the cumulative total stayed identical, i.e. the same guest
work was interpreted by a different program. Three concurrent agents were rebuilding the shared
build directory underneath. Two runs of one save, identical total but different share is the
signature of a build identity change, not a measurement error; suspect identity before the
measurement path whenever two artefacts disagree. So every measurement runs a pinned copy whose
hash is written next to the number, and the runner writes a per-worker identity file naming every
worker's binary — before that gate existed, a wrong executable directory produced dozens of
silent missing rows and a green summary.

**16. Two concurrent regenerations poison every measurement in flight; check for them before
rebuilding.**

- *Prevents:* attributing to a code change a delta caused by a rebuild of the tree underneath.

The same save measured 5.25% and then 4.31% because a different agent regenerated the shared tree
between the runs, an hour apart. Before rebuilding, look for running instances of the build
output whose argument path you do not own, and *wait* for them; never kill them. State plainly
when you regenerated and what the tree looked like either side of it, so a reader can tell a
program change from a program swap.

**17. Any state file that describes a program must be refreshed in the same change as the program.**

- *Prevents:* a gate that passes while the program on disk is not what the gate believes.

The recorded lock kept claiming an emit mode the tree did not have, and re-running the checker
against it while the program silently differed is exactly the false pass it was written to
catch. A build that cannot be reproduced from the committed tree makes every earlier symbol
count suspect — two counts of the same tree differed by eighty percent and remain
indistinguishable until the program is reproducible, so a count is never an identity fact
without the command and the tree that produced it. Keep the recipe and its digest in the lock,
and if you must compare an artefact pair, identify the pair by (framework revision, recipe
digest, generated-program digest).

**18. A file that arrives through a bounded pipe or heredoc may have been truncated silently.**

- *Prevents:* building on a half-written artefact and mistaking the damage for corruption.

A multi-megabyte generated source file was piped through a command that bounded its output, and
some files in a set of measurement rounds arrived truncated — no error, no non-zero exit. Twice
the loss was blamed on the generator, and both times re-running the same measurement with the
file read directly produced a different answer, i.e. the instrument was at fault. An artefact
that exists only as an unversioned file on some other host is a scratch artefact, not the
record: write the durable copy into the versioned tree, and verify size and hash after any
transfer that moves more than a megabyte. A related, deadlier shape: truncating a file by
reading a bounded amount of itself and writing that back destroys the remainder when the bound
is miscalculated and there is no copy to restore from.

**19. A generator that rewrites a file from its head can silently delete everything below a
delimited block.**

- *Prevents:* losing hand-authored configuration without any warning.

Two generation passes opened their target file for writing and emitted only the text before
their own BEGIN marker plus the regenerated block — every hand-authored line below that marker
disappeared on the next generation, silently. This cost seventy declared sites in one bank.
Author additions in the tree's own config above the marker (or in a file with no marker), never
into a staging copy the build deletes and re-copies first, and verify by grepping the generator's
actual input directory — not the tree, not the staging copy. Corollary: a manifest is evidence
about a variant only if its modification time postdates the regeneration, and counts must be
read from that file.

**20. A waiver or narrowing applied to a comparison must be counted and named, and its scope
stated in the verdict.**

- *Prevents:* a "pass" that is true only inside a range nobody defined.

A co-simulation mask was believed to cover "dead stack bytes" and was assumed to be consulted
when the state hashes disagreed; it never was — the state hash covers the full memory, and the
mask only feeds a classification helper that refuses to answer unless the only differing field is
memory. Under it, at least two thousand divergence events were absorbed invisibly on a run that
halted before printing a tally, and the byte it waived turned out to be the earliest symptom of
the bug still open. Mask membership needs a writer citation — a file and line showing what
writes the byte and why its value is not player-visible — and one band labelled "dead residue"
was proved to carry a live character's health and mana. A gate pass therefore asserts: guest
state agrees at every checkpoint *outside the listed ranges*, and never sub-frame timing
agreement. Any run whose purpose is to find a divergence runs unmasked, and the count of waived
events belongs in every report.
