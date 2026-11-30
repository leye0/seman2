# Seman2 contract

- Work directly on main; leave no open pull requests.
- Prefer existing linguistic engines, models, annotated corpora and extensible inventories (lexica, morphological paradigms, valency and construction inventories). ERG/ACE is a valuable provider, not an exclusive grammatical authority. Multiple providers and model-assisted consolidation are permitted. Never reintroduce handcrafted granular production rules, source-specific parse plans, semantic recipe dispatch or benchmark-specific fixes.
- Keep the source extraction and quote/discourse graph lossless. Original semicolons, punctuation, quote marks, book offsets and source identities survive. No manufactured punctuation or silently closed quotations. Context-dependent units remain visible.
- Source constituent roles/governors are provisional. Whole-utterance native results and separately parsed speech/reporting spans are distinct; never count a component as proof of a full analysis. Preserve all returned MRS, derivations, ranks and quality flags.
- Preserve the Novel-1000 v3 manifest and exact source anchors. Fail on source drift. Coverage is not correctness; opacity and resource failures remain explicit.
- Enrichment from WordNet/VerbNet/FrameNet or historical lexical observations must be separate, provenance-bearing and validated against independent annotations; never silently rewrite source or native MRS.
- Run retained source tests and native benchmark. Historical engine and experimental data are in Git history, not active grammar.

- Keep external providers' original observations separately. Generic evidence-based consolidation, candidate ranking and correction are permitted; preserve alternatives and explicit disagreements with provenance. Extending reusable inventories is encouraged when grounded in documented linguistic resources and validated on independent examples. Do not force outputs through ad hoc lexical overrides, synonym substitution or granular rules. Evaluation examples must never become implementation rules. A consolidated analysis is its own representation, never a fabricated native ERG MRS.

- Primary success metric: Novel-1000 whole-source grammatical correctness, not coverage or isolated semantic metrics. Maintain case-level verdicts (perfect, imperfect, failure, unverified) bound to exact source and output, report all 1000 and explicit errors, and re-review changed outputs. Never infer correctness from provider agreement or lack of opacity; preserve the independent evidence and do not tune production rules to benchmark examples.
