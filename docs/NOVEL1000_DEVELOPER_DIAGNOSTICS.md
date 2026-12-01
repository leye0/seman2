# Developer-led diagnostic campaign

User clarified that OpenRouter is a batch linguistic reviewer; the developer
(ChatGPT) must use the report to make generalized code/resource improvements.
Do not substitute corrected benchmark annotations for better production parsing.

Audit the frozen first native reading: original rank one, or retry rank one
if absent, or augmented YY rank one if still absent. This is the experimental
fallback baseline, not the production default. Provide exact source/context,
selected tree+MRS, HanLP observation and all other candidate trees as clues.
Original full alternative MRS/derivation remains in the evidence artifacts.
MiMo Pro reports grammatical error, observed vs expected, source quote,
linguistic motivation, probable cause and a concrete resource investigation.
It does not output a replacement grammar or a benchmark-specific patch.
The model's judgments and proposed causes are preliminary; source quotes
and IDs are checked, not evidence of linguistic truth.

Ten disjoint 100-case shards, groups of four, up to three concurrent requests
across jobs. 250 planned calls plus bounded 429 retries (320 max). Thinking
disabled for concise diagnostic output, 8000 output tokens per batch.
Estimated gate USD 1 per shard (USD 10 total); reservations use conservative
input-byte estimates, actual reported usage reconciled, missing usage charged
at estimate. This is not a contractual dollar cap: use a capped API key.
Any missing, rejected or budget-stopped case remains explicitly unverified,
except directly observed native coverage failure. Raw replies retained.

Merge produces reports.jsonl (all 1000 exact source/reading identities),
families.json (full diagnostic groups with distinct case counts),
developer_report.md (prioritized examples), and summary.json.
Developer inspects actual evidence, selects high-impact reusable hypotheses,
checks provider/corpus resources, implements generalized improvements and
runs regression/held-out tests. No model can modify the engine or evaluator.
No production grammar changes in this campaign commit; the report is
the input to subsequent developer work, not a new score certified as gold.
