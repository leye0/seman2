# Rapid path to whole-source grammatical correctness

Stop serial lexical and resource experiments as the primary workflow. Use
all existing observations in parallel over the frozen 1000. First generate
independent source-only reference proposals with context; separately review
the actual whole native readings and compare the proposals. Use a different
model/reviewer for adjudication. Accept no incomplete or unresolved candidate
as perfect. Check every changed output and preserve previous correct outputs.
Human or expert adjudication remains necessary for a certified 100% score.

The export produces reference.jsonl (1000 blind packets), evidence.jsonl
(same sources, native candidates with exact hashes and independent HanLP),
and two review prompts. Context is from the pinned cleaned books. All full
native derivations remain in the referenced original artifacts. No external
API is called and no money is spent by export. Source-only annotation and
candidate review are independent stages; never show prior benchmark verdicts
to the reference annotator. Use model/API batching and parallelism if approved.
Do not use these benchmark references as case-specific production rules.

Architectural decision requiring explicit approval: if ERG has no acceptable
whole reading, a separately identified complete grammatical analysis from
a neural model or another existing parser may be returned as the selected
analysis instead of forcing ERG to represent it. This would change the
ERG-only production contract in AGENTS.md. Until approval, the corrected
analysis is research evidence only, never a replacement MRS or production
grammar. The original native outputs remain intact either way.
