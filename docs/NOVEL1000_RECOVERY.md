# Novel-1000 recovery

Primary target remains exact whole-phrase grammatical correctness. The
review ledger records another complete correct alternative for Q3-292 rank 2,
not a deployed correction.

Replay the exact 43 native no-result cases, all 39 reviewed source units
with native readings, and 25 deterministic controls from the frozen 1000.
Two settings: memory-only 2400/3000 MB (unchanged 10 seconds, 10 results);
search 2400/3000 MB, 20 seconds and 50 results. Retain every native response,
compare exact reviewed reading hashes and report changed/unverified separately.
Coverage recovery and additional candidates are not correctness gains.
Compare known perfect first readings before/after; no new rule or production
parameter change. Native derivation IDs may change, requiring re-review.

Use the already integrated HanLP ModernBERT model for native tokens, lemmas,
POS, UD dependencies and constituency on **all 1000** original inputs, not
only semantic roles. Store all native tasks with source anchors, explicit
alignment failures and the untouched ERG result separately. This is the
evidence for future grammar review and candidate ranking, not a second
production grammar. Never count source-aligned provider outputs as perfect.
