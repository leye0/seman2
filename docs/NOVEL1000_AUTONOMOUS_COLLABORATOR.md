# Autonomous OpenRouter collaborator

## Architecture

The previous benchmark (46565276275) produced 5/6 structurally valid
thinking-enabled consolidations, one provisional perfect, four imperfect,
one invalid. Do not regenerate all six. Start from those exact compact
outputs and independent Gemini audits. Preserve the perfect seed.

The collaborator uses MiMo Pro as a patch editor and diagnostic researcher,
not as a second parser invoked blindly. The editor receives the source,
all existing provider observations, current compact proposal and the last
concrete technical error or full grammatical audit. Its typed operation
can replace a specific grammatical axis, append a complete alternative,
remove an unjustified alternative or record unresolved uncertainty.
Rationale and resource hypotheses are separately recorded. Non-targeted
axes are preserved; deterministic validation checks exact source coverage
and evidence indices. Every valid new proposal receives a blind full
Gemini 3.1 Pro audit using the existing audit prompt. Repeat automatically
until provisional perfect, budget or round limit. No human intervention
between rounds. A perfect seed is never edited. Do not replace a valid
imperfect seed with a merely different imperfect candidate; keep all
attempts. When no valid seed exists, an independently reviewed valid
candidate may be selected provisionally even if imperfect.

The model never executes code, modifies tests, changes source text, writes
production grammar, controls arbitrary tools or accesses repository secrets.
The workflow is read-only. Only typed data is modified. Old and new audits
are bound to exact proposal/source hashes. All raw responses, patches,
diagnoses, decisions and costs are retained. The reviewer can still be
wrong: perfect is provisional, not human-certified ground truth.

## Development collaborator

The patch editor also proposes specific reusable resource hypotheses:
existing lexicon/corpus/engine, diagnosis, lookup or inventory extension,
and independent validation design. These are written to a separate
resource_backlog.json, explicitly unverified. No benchmark-specific rules
or automatic inventory activation. The next development stage must resolve
resource IDs against actual providers, test on independent held-out text,
and run native regression tests before any generalized inventory change
is promoted. This first implementation automates the analysis repair loop,
not unrestricted repository development or autonomous resource installation.

## Execution

Initial bounded pilot: six frozen sources, two rounds, two workers, up to
20 new requests, estimated USD 2.50 gate with per-model rate caps. A capped
OpenRouter key remains the only reliable account-side spend ceiling.
Budget reservations use conservative UTF-8 byte estimates plus completion
limits, then reconcile reported actual usage; missing usage is accounted
at the estimate and visible. No automatic retry after a run is requeued.
The ledger explicitly reports 994 outside-pilot sources as unverified.
No 1000-case scaling until this protocol demonstrates real improvement.
Manual dispatch defaults to dry run. One authorized commit triggers the
initial paid run. Tests use fake transports, including a two-round repair,
immutability, preservation, duplicate/no-op rejection and budget gates.
