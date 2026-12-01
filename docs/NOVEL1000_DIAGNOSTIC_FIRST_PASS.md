# First developer improvement from diagnostic campaign

Six completed shards (600 cases): 576 structurally accepted reports.
MiMo's raw verdict distribution is 487 failure, 65 unverified, 48 perfect;
469 failure labels have a selected native reading. The label is therefore
not interpreted as missing parser coverage. Many comments conflate different
grammatical representations. No score improvement inferred from these reports.

Checked against original native trees and independent HanLP predictions:
Q3-42 opaque quoted foreign-word sequence versus HanLP explicit reporting
subject and passive subject; Q3-162 infinitival subject (HanLP csubj);
Q3-202 auxiliary inversion (HanLP aux/nsubj); Q3-922 object control and
infinitival complement (HanLP xcomp). These are concrete gaps in the
explicit grammar interface, not blanket proof that HanLP is correct.
Q3-132 multiword lexicalization of 'no one' is not necessarily an ERG error.
No case-specific rules added.

Introduce source-anchored independent grammar_graph under existing --syntax.
Expose native lemmas/POS, dependency heads and relations, all constituency
nodes/parent-child edges, exact token/source spans. Validate cardinality,
coverage, dependency root and cycles and tree leaves. Preserve native
ERG and raw HanLP observations. No automatic replacement or reranking.
All 1000 cached HanLP observations have literal token alignment and one
root in preliminary inspection. Replay measures technical completeness,
not linguistic correctness. This is a representation improvement, not
a correction of the underlying parser weights or lexicon. Re-review
actual projected grammar and native alternatives before changing selection.
