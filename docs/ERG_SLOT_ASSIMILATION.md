# Knowledge assimilation: typed open slots (2026-12-02)

## Lexical transfer result, independently recomputed from artifacts

Run 46908840248, artifacts 15619455811 (baseline) and 15618657913 (enriched).
3783 donor lemmas; 626 historical lemmas acquire 655 distinct valence
alternatives (2620 form-bearing sense entries). The first comparator
failed because a timeout row has no tree/selected_graph. Both parsing
jobs succeeded. Commit 805dc435719b9dca6f48cfe40da9529735428d8e fixes that
missing-field bug and launches a repeat.

All 1500 source identities/spans matched in a direct comparison.

| Group | Both complete, identical tree/graph | Both complete, changed tree/graph | Recovered | Lost | Neither |
|---|---:|---:|---:|---:|---:|
| Novel-1000 | 632 | 368 | 0 | 0 | 0 |
| Historical transfer500 | 53 | 357 | 6 | 1 | 83 |

Novel-1000: 48 selected syntax trees differ, 9 root rule changes;
transfer500: 28 selected trees differ among 410 both-covered cases.
Graph differences include lexical sense inventory changes and cannot be
interpreted as 725 grammatical changes. Median historical 20.325 ms vs
20.975 ms on Novel-1000, not controlled on one runner. Extension completion
411/500 -> 416/500. This is not an accuracy gain. N1111 has promising
finite coordination/perfect recovery; N1138 wrongly treats 'says you'
as an imperative, N1495 wrongly treats 'readily obeyed' as an imperative
and misses the matrix subject. N1292's lost baseline had a defective
inversion and nominalized 'little'. Q3-920 is a clear regression from
two clauses to an oversized subject NP; Q3-959 replaces a poor copular
reading with an erroneous passive. Do not promote this lexical supplement.

## New controlled experiment: open direct-object interface

Pinned donor ERG f017ef8e9237bf7261bd12f605c4fab3d363cc9b, syntax.tdl:
non_wh_rel_cl (a nominal modifier binds a nominal SLASH value),
fin_non_wh_rel_cl (finite clause conditions),
basic_basic_v_coord_phr (shared subject constraints),
basic_v_coord_phr_fin (compatible finite form). This is a deliberately
restricted projection of those mechanisms, NOT a general TDL compiler.
ERG's full typed feature structures, nonlocal lists, case, control,
scope and coordination algebra are not reproduced. Lexical marker types
n_-_pr-rel-what_le and n_-_pr-rel-nwh_le are acquired from lexicon.tdl.

The historical grammar already uses VP-GAP and individual relative
recipes but has no general propagation of the lexical owner through
a perfect carrier, modifier or coordinated open predicate. The experimental
compiler transfer_erg_slot_composition.py reads the existing transitive
rule templates, removes their overt object slot, and emits a restricted
common open-object category and composition rules. Each producer must
have a lexically attested transitive candidate. Finite subject agreement
is shared through composition; coordination requires both children to
supply an open object. The relative takes its overt subject and the
nominal head closes the open slot. Semantic actions retain predicate
owners, add syntactic SUBJECT/OBJECT/RELATIVE_MODIFIER links without
assigning thematic roles, and avoid making auxiliary verbs the object
owner. No per-source patterns or test-set lookups. The donor type
identifiers and file hashes are kept in the experiment.

The compiler applies changes only to a separate historical checkout.
The previous valence supplement is deliberately NOT applied, so its
effect is separable. This is the first family, not a completed solution
for all grammatical composition. It does not yet handle unrestricted
embedded extraction, preposition/possessor gaps, raising or shared
subject across arbitrary structures. The existing legacy alternatives
remain; a new analysis can lose to a defective old reading, and
unification may still overgenerate. Those are measured outcomes.

Runs:
- 46927141126: both historical versions, 1500 identical passages,
  direct grammar suite, exact changed tree/graph comparison.
- 46927368420: independent UD EWT TEST object-relative links from
  explicit relative-marker or enhanced object arcs, exact raw source
  and spans, plus independent positive/negative compositional controls.
  Gold labels are never provided to parser. This diagnostic measures
  restricted antecedent/predicate edges, not overall accuracy or full
  grammar correctness. Report excluded alignments and lengths.
- 46927128366: repaired lexical comparison replay.

No production parser modification or runtime ACE dependency; no
promotion until results, regressions and exact selected trees are reviewed.
