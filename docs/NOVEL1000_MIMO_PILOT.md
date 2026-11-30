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
