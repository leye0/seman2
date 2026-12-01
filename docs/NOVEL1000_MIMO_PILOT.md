# MiMo first pilot and compact follow-up

Run 46526826647, artifact 15430927253: 20 reference requests, 2 valid,
17 finish_reason length and one malformed JSON; 20 synthesis requests,
zero valid, 11 finish_reason length and 9 HTTP 429. No paired results
eligible for verifier. Total reported cost USD 0.0699038544. Several
responses consumed 5999 of 6000 completion tokens on reasoning and
produced no content. Workflow success is not grammatical success.

Follow-up is a single six-case pilot on the same fixed sample prefix.
Two concurrent requests, sequential stages, explicit reasoning disabled,
compact claim representation, exact source anchoring by neutral
non-whitespace atoms (not a grammatical tokenizer). Token claims may
merge atoms, and every token span is checked after deterministic expansion
to the existing schema. Deduplicate native trees/MRS losslessly, preserve
all candidate provenance and raw responses. Evidence names become integer
indices. No grammar rules, no automatic paid retry. Max 18 calls.
A valid format is not a correct analysis; independent audit remains required.

## Controlled model comparison

Reuse Flash's six-case pilot (run 46529259276). Repeat identical atom-anchored reference and synthesis prompts with MiMo V2.6 Pro and Claude Sonnet 4.6; same 6000-token output limit, reasoning off, two workers per model. Model-specific price ceilings permit Pro and Sonnet routing. Maximum 24 fresh generation requests; independent Gemini 3.1 Pro blind audit of all technically valid consolidations (at most 14 including the two existing Flash outputs). The judge does not see model identity or previous verdicts and does not need a valid paired reference. Report all six cases per model, invalid outputs separately, cost and quality. Proposals with unresolved issues are never credited perfect. Single-reviewer provisional evaluation, not certified gold. One-time push trigger only, no automatic paid retry.

## MiMo Pro reasoning-enabled paired pilot

Run 46539089105: Pro off 5/6 reference, 3/6 synthesis, one preliminary perfect, one imperfect and one truncated audit. Flash 0/6 reference, 2/6 synthesis, no credited perfect. Sonnet HTTP 400 for all calls (not a quality measurement). Pro generation cost USD 0.04117828284, prior judge cost USD 0.259332. New paired test keeps exact six cases, source/evidence prompts and JSON schema. Enable reasoning explicitly, raise max completion from 6000 to 32000 and request socket timeout from 180 to 600 seconds. Two parallel stage jobs, one worker each. Maximum 12 generation calls and seven new Gemini audits (reuse two completed previous Pro audits by exact hash, retry one incomplete; up to six new valid proposals). Audit prompt and model unchanged, output ceiling increased to 16000 to avoid truncation. Report per-case transitions, actual reasoning tokens, costs, latency and separate technical failures. This varies thinking and output budget jointly; cannot attribute any gain solely to thinking. No automatic paid retries or production changes.
