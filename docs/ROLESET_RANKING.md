# Roleset ranking follow-up

The first contextual roleset audit (run 46346398215) on 182 fresh dev
predicates found 175 exact verbal alias candidates containing gold
with annotated lemmas and 167 with anchored spaCy lemmas. Lexicographic
first was correct for 135 / 130; unique best contextual shared-frame
rank was correct for 134 / 129. Best-rank sets contained gold for
143 / 138. Thus the contextual mapping alone is not a demonstrated
improvement over the naive baseline.

The follow-up uses official UP train predicate frequencies, excluding
exact source hashes of prior and new evaluations, plus a small statistical
ranker fitted on the 379 previous predicate observations. Evaluate
frequency alone, context alone and both on 100 new dev sentences
excluding the original campaign and both previous dev samples.
Keep all scores, candidate definitions and native evidence. No handcrafted
linguistic rules, no production changes or gold roleset supplied to scoring.
A tie is retained as a set, not broken using the annotation.
