# Primary benchmark: grammatical correctness on Novel-1000

The project objective is 1000/1000 grammatically correct and complete
whole-source analyses, not maximum native coverage or semantic inventory
availability. Evaluate the actually returned rank-one tree, derivation
and MRS against the original text (including source context as needed).
A valid ambiguity or context-dependent ellipsis is not an error.
An alternative reading is credited only after independent whole-reading
review; no pooling of individual relations across incompatible readings.

Four verdicts: perfect (no identified grammatical error or omission after
complete review), imperfect (at least one explicit error or omission),
failure (no usable whole-source analysis), unverified (insufficient evidence).
A native no-result is failure; a native opacity flag alone is never failure
or imperfect. Perfect judgments are provisional until independently
adjudicated. Report all 1000, not just a reviewed subset; do not infer a
full-corpus accuracy percentage from a small review sample.

Review axes: lexical category, morphology (tense/aspect/voice/agreement),
constituents and grammatical functions, clause hierarchy and complements,
modifiers/attachment, coordination/scope, control and ellipsis,
reported speech/vocatives, source fidelity. Check native derivation where
tree or MRS lacks the information. Record source hash, exact reading hash,
rank and explicit evidence. Re-review changed output; never transfer a
verdict merely because the case ID matches. Gold judgments are research
data, never parser rules.

Initial review: fixed hash order `grammar-review-v1:<case_id>`, first 16
cases from frozen run 46342891990, artifact 15343551188. Single model
reviewer saw source and native predictions; not blind or independently
adjudicated. The existing 43 no-result cases remain failures. Review
records identify specific errors and preliminary positive judgments;
two uncertain cases remain unverified. Source hashes and reading hashes
bind each verdict to the actual output. Full candidate MRS and derivations
remain in the native artifact. No new inference rules or engine changes.

Reproduce using `python -m scripts.novel_grammar_review --native
PATH/erg-full --out PATH/review` with PYTHONPATH=superparser.
The frozen Actions artifact has limited retention; after expiry reproduce
the pinned native run and re-review changed reading hashes. Do not
silently transfer old verdicts to new outputs.

Historical legacy completeness, 957 native-covered cases and all SRL/WSD
metrics remain secondary diagnostics, not the primary accuracy score.

## Second review batch

Extended the fixed sequence through 40 source units (one native no-result,
39 inspected rank-one readings). Added exact whole-reading alternative
reviews for Q3-290 rank 10 and Q3-341 rank 2. The primary metric remains
rank one; a perfect alternative does not change a rank-one verdict.
A structurally admissible ambiguous attachment is not automatically wrong.
The alternative count is a lower bound on individually reviewed readings,
not an exhaustive search of all candidates. New verdicts remain preliminary.
