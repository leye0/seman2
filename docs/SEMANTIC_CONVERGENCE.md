# Evidence convergence and contextual rolesets

Two independent research harnesses; no production candidate filtering.

## Convergence

Frozen 650 UP test sentences are deterministically divided into 500 fitting
and 150 calibration cases. Fresh 100 UP dev sentences are source-disjoint
from discovery and the previously evaluated 100 dev sentences. All three
native providers are replayed on the fresh cases. The small experimental
logistic regression uses provider span support, native path and reading
support, token distance and candidate labels, not gold labels as input.
Gold predicate anchors are supplied. Threshold selected on calibration F1
only, and all scored candidates are retained. The head universe includes
all native graph and SRL candidates; the labeled universe includes only
labels supplied by SRL. Ablations of features use a common candidate
universe, so they are not independent provider-removal benchmarks.
Precision/recall concern projected head annotations, not semantic truth.

## Roleset evidence

PropBank exact verbal aliases produce an inventory; each candidate receives
all published VerbAtlas links to the entire contextual WordNet sense list.
Best supported WordNet rank is a diagnostic set; ties and unmapped cases
remain explicit. Evaluate gold lemma versus exact anchored spaCy lemma
with gold predicate position, and compare deterministic first alias.
No roleset ID invented, no grammatical repair, no candidate removed.
PropBank version drift and unknown provider training overlap remain limits.

The prior graph benchmark gave 3220/3234 unlabeled head-pair coverage with
all three providers, but added 3889 unmatched candidates for 34 newly
covered heads. The goal is to test discrimination rather than maximize
a union that conceals ambiguity. Prior retained Novel-1000 totals were
957 native covered, 8450 readings, 43 failures.
