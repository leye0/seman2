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

The user clarified that ERG exclusivity was not intended. Existing tools and reusable, extensible linguistic inventories are preferred, not mandatory. A consolidated grammatical representation may use multiple engines and model-based corrections; preserve native outputs, provenance, ambiguity and disagreements. No benchmark-specific or granular handcrafted rules.

## MiMo pilot

The source/evidence export completed (run 46522050440): 1,000 sources, 9,095
per-source distinct readings, 34 without native candidates. The new
novel_openrouter script defaults to a no-network dry run for 20 fixed
hash-ordered sources. Separate blind reference and synthesis requests use
xiaomi/mimo-v2.6-flash, strict JSON schema and exact source span checks.
The third stage accepts both result files and requires a distinct verifier
model; prefer a different model family. All responses/usage are retained.
No model judgments are certified gold. Schema v1 is a research proposal
format, not yet the production grammatical representation.

Paid run is manual workflow_dispatch only, execute=true, with
OPENROUTER_API_KEY in Actions secrets. Use a dedicated OpenRouter key with
a provider-side dollar spending limit; request count and output limits do
not themselves enforce a dollar ceiling. No automatic retry or paid
fallback. Dry-run plans measure UTF-8 input bytes, not tokenizer counts.
The workflow runs reference and synthesis; verifier can be invoked with
--stage verify --reference PATH/results.jsonl --proposal PATH/results.jsonl
--model OTHER_MODEL --execute. Start with 20, inspect validity, independent
quality and actual costs before scaling to 1000. No API calls at push.

## Throughput improvements

Optional `--compact` losslessly dictionary-encodes identical tree and MRS strings across candidates, preserving hashes, ranks, flags and all observations. The dry-run reports full versus compact prompt bytes, including a 1000-case compact plan. Optional `--reasoning off` is a provider-dependent experimental setting, not assumed equivalent in quality. Each request records elapsed time, finish reasons, errors and reported reasoning-token usage. No additional paid calls are launched by these changes; the first pilot is immutable.
