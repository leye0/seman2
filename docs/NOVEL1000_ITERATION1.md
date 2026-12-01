# Iteration 1: developer-led whole grammar cycle

Use the actual 1000-case diagnostic report (artifact 15523484097). Confirmed
large families: representation/constituents 79, unknown/constituents 63,
unknown/clause hierarchy/PropBank 47, lexical inventory/constituents/WordNet
32. Some judgments contradict their own explanation (Q3-881), while
opaque quoted sequences (Q3-661) and clausal subjects (Q3-181) motivate
exploiting a complete existing syntax provider rather than patching ERG
per sentence. Lexicalized expressions (Q3-922) motivate the prior full
publisher inventory bridge. No case-specific correction.

The experimental CLI --integrated-grammar now exposes a selected
source-anchored syntax graph, with spaCy native morphology at exact source
spans, plus full WordNet/PropBank candidate lookup when a verified
PropBank directory is supplied. Retain native ERG MRS separately; if the
syntax graph is structurally unusable, fall back to the native whole
reading or explicit no analysis. Do not invent control/ellipsis or merge
incompatible relations. Both providers' predictions remain visible. No
automatic ranking or production-default change. The independent Treebank
ranker is still a separate experiment.

Use identical frozen source packets and native first reading selection
as the previous diagnostic campaign (original, retry, augmented YY).
The two selected primary grammatical representations (native tree/MRS,
integrated syntax+morphology) are separately hashed and audited under the
same grammatical criterion. Reviewers see the source/context and both
anonymized outputs in shuffled order, no prior grades, no corrections.
Format can reveal provider type; this is not perfectly blind. The audit
scores actual grammatical claims, not potential candidates or evidence.
Nine axes required, exact quoted diagnostics for every error/missing axis.
MiMo Pro and Gemini 2.5 Flash-Lite independently evaluate, reasoning off,
four cases per call. Perfect requires both judges to accept every
applicable axis, with no uncertainty. Both imperfect gives imperfect;
disagreement/missing audit is unverified; absent output is failure.
No human-certified ground truth, no proxy metric replaces whole accuracy.
Keep all 1000 denominators, output hashes, raw reviews and concrete
error families for the next developer iteration. No changes to outputs
after evaluation. The model cannot write code or change the rubric.

Budget gate: 20 shards x estimated USD 0.50, max 30 calls each,
500 nominal requests with 4 cases each across two judges; explicit
unverified records for missing or rejected reports. Not a contractual
spending cap; use a capped API key. Tests precede paid work. Native
benchmark/source regressions run independently. No promotion until
reviewed whole accuracy shows a real gain and regressions are examined.
