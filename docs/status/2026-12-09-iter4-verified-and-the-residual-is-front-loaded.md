# iter4 verified on its own build, and the residual is front-loaded

## Verification (measured 2026-12-09)

Re-ran the 885k playthrough measurement on the machine that produced the number — against the
same harvested states, capturing the build identity **first** this time:

- executable sha256 `57fd00c4a70a1c2521a5c28e…`, size 45,631,000 B
- `port/src/gen/program_manifest.json`: **4360 nodes**

Result, identical to the shipped figure:

```
interp-stats exit f=885173 insns=172764962 cycles=631019767 of 40302065620 (1.5657% interpreted)
```

So **1.5657 % is a real, reproducible measurement of this tree's build.** The suspicion that the figure
belonged to a build not present on any accessible host is refuted: it reproduces, at the same
denominator, on the build that produced it, from independent harvested states, with the identical
segment boundaries (`of` at segments 1–8: 4,956,937,252 / 9,964,278,726 / 15,107,907,748 /
20,270,632,411 / 25,218,035,031 / 30,343,301,280 / 35,326,933,566 / 40,302,065,620).

What stays true from the same investigation, and is binding:

- figures are not comparable across builds — identical corpus work showed a **4.6×** difference in
  interpreted cycles between programs (+0.0027 % on guest cycles);
- the corpus is a **correctness** sample, never a timing gate;
- every figure carries ROM sha256 + generated-program digest + executable sha256.

## Where the residual lives (same run, per segment)

| seg | frame end | interp cycles | all cycles (`of`) | share |
|---|---|---|---|---|
| 1 | 110648 | 187,968,861 | 4,956,937,252 | **3.7920 %** |
| 2 | 221295 | 107,152,780 | 9,964,278,726 | 1.0754 % |
| 3 | 331942 | 33,509,239 | 15,107,907,748 | 0.2218 % |
| 4 | 442589 | 40,868,792 | 20,270,632,411 | 0.2016 % |
| 5 | 553236 | 79,668,987 | 25,218,035,031 | 0.3159 % |
| 6 | 663883 | 37,476,280 | 30,343,301,280 | 0.1235 % |
| 7 | 774530 | 73,609,340 | 35,326,933,566 | 0.2084 % |
| 8 | 885173 | 70,765,488 | 40,302,065,620 | 0.1756 % |
| total | 885173 | 631,019,767 | 40,302,065,620 | 1.5657 % |

**Segment 1 carries 187,968,861 of 631,019,767 interpreted cycles — 29.8 % of the residual inside
12.5 % of the frames.** Segments 1+2 carry 46.8 % inside 25 %. Every later segment sits between
0.1235 % and 0.3159 %; the opening is 12–30× heavier than the steady state.

Interpretation: the residual is **front-loaded**. The opening of the game (title/attract, intro
cinematics, the early event-script stretch) is where the interpreted work is, and the steady-state
gameplay the corpus windows sampled is comparatively clean. This is the stratified basis the census
must use — arriving-kind shares computed **per window**, with segment 1 as the priority target, not in
aggregate.

Correction of record: the earlier "the residual concentrates where the game is busiest" claim was
drawn from a different build's corpus numbers and was invalid as stated (see the provenance section of
`docs/plan/2026-12-09-toward-zero-and-readable-c.md`). The measured statement is the opposite in
direction and much more actionable: the residual concentrates where the game is **starting**.
