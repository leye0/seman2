# Post-campaign evidence audit (research only)

Source run 46160665707, manifest ec3d76c8bd642d7ff1b503334f7c4d16531acb9352ef2578f7ecd8cff9384834.
All six original artifacts downloaded and inspected. The evidence workflow reuses
them without models or source downloads. Original artifacts expire 2026-12-28;
reproduction after expiry requires a verified replacement run.

## Observed evidence (original artifacts, not a new model benchmark)

- 247 common SRL misses: both models cover the gold head under another label in
  139; only one does so in 60; neither in 48. All 650 external token sequences
  align exactly for both models. These are span observations, not adjudications.
  Example UP:answers-20111108102205AArwNzY_ans-0005: come_up.11 / C-ARG1
  at "with" is a continuation-label discrepancy; inspect the original frames.
  Example UP:weblog-juancole.com_juancole_20040722101300_ENG_20040722_101300-0031 (find by sentence
  "The plan was all set and could have succeeded."): succeed.01 gold ARG1,
  both native ARG0. Do not assume ARG0 means grammatical subject.
  UP1 uses PropBank 3.0 conventions and projected heads, not complete spans.
  See https://github.com/UniversalPropositions/UP-1.0 and
  https://catalog.ldc.upenn.edu/docs/LDC2011T03/propbank/english-propbank.pdf
  (PRR is a predicating relation in light-verb annotation; C-/R- encode
  continuation/reference, not interchangeable role labels).
- WSD: all 50 misses contain the gold sense among alternatives: rank 2 = 33,
  rank 3 = 9, rank 4 = 2, rank 5+ = 6. Top-2 availability 183/200, top-3
  192/200, not automatic accuracy. No inventory expansion justified for these.
  WSD:semeval2015.d001.s026 useful.a.01 predicted; utilitarian.s.01 contains
  annotated useful sense key. Keep both. Investigate upstream context-gloss
  batching before quantization; single-candidate optimization may not benefit
  this deliberately ambiguous WSD sample (no singleton candidates).
- WordNet 325 missing occurrences, 235 distinct lemma/POS pairs:
  noun 163, adjective 64, adverb 50, verb 48. Includes punctuation,
  contractions, names and possible tagging errors (Q3-14 Dear tagged verb);
  not 325 absent dictionary entries. Need independent full spaCy observations
  and exact inventory cross-POS lookups as evidence, never overrides.
- ERG: 127 no-analysis returns; native response explicitly records RAM limit
  during forest construction in 30, during unpacking in 3, no error field
  in 94. Q3-97 has forest RAM error. Current Parser limits chart to 1200 MB
  and unpacking to 1500 MB. 126 of 127 have HanLP frames, which do not prove
  a whole ERG analysis. Separate resource-bound replay (same source, grammar,
  ACE version; vary documented memory limits only) from grammar coverage.

## Next experimental gates

PropBank Frames pinned to the reference version is the first candidate for
roleset-definition review; SemLink/VerbAtlas inventory evidence must not choose
contextual roles. UP2 supplies span data, potentially enabling stronger
evaluation; verify overlap and terms first. No new resources installed yet.
GlossBERT upstream source: https://github.com/cruzlorite/glossbert
Benchmark exact input pair parity, ranking and held-out sense accuracy,
CPU initialization/inference and marginal RSS before any optimization.

The audit emits original gap references, native evidence, and unreviewed
adjudication status. Evidence is a research artifact, not bundled data.
No gold text or model output is checked into Git. No production behavior changes.
