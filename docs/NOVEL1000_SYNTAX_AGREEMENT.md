# Independent grammatical evidence and native reading agreement

Existing HanLP English ModernBERT large exposes UD dependencies under the
task name dep, not udep. Prior recovery syntax job failed before first
inference for this reason. This adapter calls the documented task names
tok, lem, pos, dep, con, retains all original task outputs and checks
cardinality and source alignment. CLI --syntax shares an already loaded
model if --srl is requested; no mandatory extra model dependency.

Compare every original native ERG tree to HanLP's constituency tree.
Read the publisher's bracket syntax, project constituent boundaries onto
a common case-folded sequence of non-whitespace, non-punctuation
characters; Penn bracket escapes are representation aliases only.
Require complete identical content sequence. This is a comparison view,
never parser input. Exclude the whole-sentence span and one-leaf spans,
deduplicate unary chains. Compute unlabeled bracket F1 and exact native
label F1 (no mapping between label inventories). Compare all readings;
abstain on any non-comparable reading. Suggest maximum unlabeled overlap,
breaking ties by native rank; preserve every score and reading. Do not
replace native rank or filter candidates. No use of gold in scoring.

Evaluate all 1000 original sources and all native readings against the
existing exact-hash review ledger. A suggested but unreviewed reading
is unknown, not a correction. Different conventions (ERG vs Penn) and
punctuation normalization mean agreement is not correctness. New
suggestions require whole-reading review and independent evaluation.
Previous native recovery matrix is manual-only to avoid re-running
completed resource tests for a syntax-specific correction.
