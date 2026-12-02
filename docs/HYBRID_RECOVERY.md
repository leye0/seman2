# Historical Seman2 / ERG hybrid recovery

## Frozen evidence

- Historical v3 run [44411552227](https://github.com/leye0/seman2/actions/runs/44411552227), artifact 14477069450, commit be72ff25205b07acf5cccaea42e37dc915eb069d, 2026-11-18.
- Current ERG production replay [46777173040](https://github.com/leye0/seman2/actions/runs/46777173040), artifact 15554304239.
- Last pre-migration main snapshot: 99595036d49d3756d080b9e798d94640d73aae4c.
- Downloaded both complete artifacts and directly compared each of the 1,000 exact IDs, source strings, book IDs and core spans. No resampling or source modification.

| Metric | Historical | ERG |
| --- | ---: | ---: |
| Complete selected tree + graph / native whole reading | 1000 | 957 |
| No whole output | 0 | 43 |
| Median wall time (ms) | 29.89 | 158.50 |
| Total wall time (s) | 118.697 | 470.952 |

There are 957 both-covered, 43 legacy-only, zero ERG-only and zero neither-covered cases. Historical 17 forest-budget flags, no k-best flags. Native 783 cap-reached cases, 164 rank-one opacity flags, 107 all-readings opacity flags. Coverage is not grammatical plausibility and the historical/new timing environments differ.

Historical direct-grammar suite: 120/120 annotated positives, 24/24 grammatical contrasts, 9/24 ungrammatical negatives still accepted; not a general accuracy estimate. The current engine has not been evaluated against equivalent annotation criteria. The November 26 exploratory 30-source relation comparison in NATIVE_ERG_COMPARATIVE_AUDIT.md favors ERG 64/75 vs 54/75 but measures selected relations, not whole grammar.

## Direct comparative review

`superparser/research/novel_grammar_review/legacy_native_pairs.json` binds 17 targeted direct reviews to exact source and historical tree+graph/native tree+MRS+derivation SHA-256 digests. Counts for these targeted cases: legacy 12 plausible, 4 defects, 1 unverified; ERG 8 plausible, 7 defects, 2 failures. Seven have both plausible, five only historical plausible, one only ERG plausible, four neither confirmed plausible. These are diagnostic examples, not representative estimates or proof of a production selector. Grammatical plausibility and graph completeness are deliberately separate.

Examples: Q3-854 interrogative force, Q3-859 noun gingerbread, Q3-290 adjunct attachment, Q3-561 and Q3-555 vocatives favor historical grammar. Q3-86 ERG correctly attaches wistfully and exposes shared subject and degree. Q3-835 both first readings wrong; ERG rank two plausible. Q3-957 both wrong in complementary ways. Q3-671 historical output uses a highly specialized construction; verify independent generality rather than copying it blindly.

## Reproduction and design

`scripts.compare_legacy_native` verifies all source identities, native reading counts and exact review hashes; emits full side-by-side outputs and summary. Its GitHub workflow has two jobs: immutable archive comparison and fresh, sequential runs of the last historical snapshot and current engine on one runner, with retained regression checks and pinned resources. Fresh changed reading hashes invalidate old review, not the source. The first workflow run is [46906228949](https://github.com/leye0/seman2/actions/runs/46906228949); queued at time of writing. No new runtime selector or production changes yet.

Next decision gates:
1. Preserve independent providers; isolate old engine and identify fast/general constructions versus narrowly specialized recipes.
2. Review fixed, prediction-independent strata across all 1,000 (and targeted failure/opacity examples separately). Record grammar defects and semantic omissions; verify rank alternatives where necessary. Report exact denominator, unverified count and latency.
3. Learn/calibrate a general selection mechanism only from independent annotated training/validation data, with a conservative abstention option, then freeze it before testing. Never choose by benchmark ID or treat provider agreement as correctness. Compare historical alone, ERG alone, and actual hybrid with identical sources and resource budgets; track preserved correct outputs and new regressions explicitly.
4. Retain the historical direct-grammar tests and use unseen literary text plus independent gold syntax and negative controls. Only adopt a hybrid that demonstrates net grammatical gains while protecting speed and correctness. No paid model judging.
