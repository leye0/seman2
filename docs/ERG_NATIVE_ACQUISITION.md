# Native lexical acquisition, second experiment

Run 46750379207 compiled 5,916 new count-noun entries but changed coverage
from 957 to 955 (4 recoveries, 6 losses). 898 common covered cases retain
exactly the same tree and MRS; 53 have changed tree or MRS (the 917 changed-first
reading hash comparisons are mostly not demonstrably grammatical changes: native derivations
also contain chart identifiers and scores). Do not deploy the first inventory.

The new experiment tests two separate native source extensions, against the
same baseline ERG 2025 source and ACE 0.9.34:

1. Guarded count-noun import. Protect existing native closed-class entries;
   where a native open-class homograph exists, require independently annotated
   noun uses in training splits (at least 2, at least 25% of lemma uses).
   Reject conflicting observed surface forms. Unattested genuinely missing
   forms can still be acquired from dictionary agreement. These experimental
   admission thresholds are corpus-wide and not runtime grammar rules.
2. Native upstream import. ERG maintainers have added WordNet-migration
   inventories (lex-new.tdl, lex-wn.tdl, letypes-wn-*) after the 2025 release:
   https://github.com/delph-in/erg/commit/67f5564da217548c254b1fb8264112243907dca5
   https://github.com/delph-in/erg/tree/13b615ab607374ed7cafe753830e23043a22b71d
   The standard english.tdl does not load these inventories yet. Port only
   unique single-word entries with a compatible existing native lexical type
   (or a unique equivalent of its upstream one-parent alias) and independent train-corpus attestation. Preserve upstream predicate, orthography, onset
   and lexical type provenance. The port is parsing-only: no new SEM-I
   signatures are inferred, because a native type has heterogeneous signatures
   across predicates. No guessed verb valency; complex entries,
   new types, existing words and competing senses are deferred. This is a
   deliberately limited backport, not the complete experimental WordNet grammar.
   See https://delph-in.github.io/docs/erg/ErgLeTypes/ for native lexical types.

Training uses pinned independent UD GUM, EWT and LinES train splits; probes
use independent GUM dev/test. No Novel-1000 source or judgment is used to
acquire entries. Compare all 1000 exact sources, preserve rank-one and all
native outputs, record provenance and report coverage and predicate diagnostics
separately from human whole-grammar verdicts. Both extensions are experimental,
not production defaults. No OpenRouter.

Next native mechanism to investigate after evidence: ERG's own MaxEnt
redwoods.mem ranking and native lexical filtering. Existing filtering can
suppress generic entries when a native entry is introduced; that is one
reason lexical growth alone need not be monotonic.

First run 46773450732: retained tests passed and the guarded inventory
contained 5,174 entries. The upstream admission gate admitted none because
native types have multiple SEM-I signatures and native alias definitions
span multiple lines in both letypes.tdl and lextypes.tdl. Corrected alias
reading and replaced the inappropriate signature-union gate with a native
parsing-only port of independent corpus-attested entries. The baseline SEM-I
is unchanged for the upstream variant; generation and SEM-I completeness are
not certified. Guarded and baseline can continue even if upstream is empty.

## Completed comparison and next controlled experiment

Run 46774024197 succeeded for all three variants. The guarded variant
retains 925 identical tree/MRS results, changes 31, loses 1, and has
43 shared failures (956 covered). The upstream parsing-only inventory
contains 1,853 entries; it retains 917 identical tree/MRS results,
changes 39, loses 1 and recovers 1 (957 covered, 42 shared failures).
These are diagnostics, not correctness. The paired upstream review is
in `superparser/research/novel_grammar_review/upstream_wordnet_enrichment.json`.
The recovered Q3-772 dialogue remains incorrect; the lost Q3-547
baseline is already grammatically incorrect. Q3-859 is an actual
preliminary imperfect-to-perfect transition. Do not activate either
inventory in production.

The upstream held-out GUM dev/test probes have 85 target tokens; the
new native predicate occurs at rank one for 51 and in any returned
reading for 62. The surface POS diagnostic rises from 13 to 53; this
does not certify the whole analysis. The guarded inventory's held-out
probe has 87 target tokens and reports zero exact new predicates at
rank one; investigate independently before claiming a lexical gain.

### Native lexical filtering and ranking

In pinned ERG 2025, `lfr.tdl` defines `generic_non_ne+native_lfr`:
a native lexical edge suppresses generic non-NE edges at the same chart
position, irrespective of broad grammatical category. This mechanism
can remove viable generic hypotheses when an inventory gains a native
entry. See https://delph-in.github.io/docs/garage/ChartMapping/ and
https://github.com/delph-in/erg/blob/2025/lfr.tdl.

The new experimental workflow `erg-native-filter-ablation.yml` disables
only that existing rule, with a literal source-state assertion, in both
original ERG and upstream-enriched ERG. The existing named-entity and
all other filtering rules are unchanged. It recompiles and runs the full
frozen corpus, retained tests and held-out probes; reuses the two
matching filter-on artifacts from 46774024197, verifies resource,
inventory, ACE and manifest identities, and compares three paired
conditions. The design separates effects of the native filter itself
from the lexical extension. This is an ablation, not a proposed
production grammar or a benchmark-specific correction. It may increase
ambiguity and resource exhaustion; retain those failures.

The native MaxEnt model is byte-identical (Git blob
c6ec96b75b53a24ec989a56e542da10ae16132f4) between the 2025 source and
the experimental WordNet commit. Native FFTB training is documented
at https://delph-in.github.io/docs/tools/FftbTop/ (art/mkprof, ffmaster,
ffworker). Investigate tool-version compatibility first: the public
acetools bundle currently listed tops out at 0.9.31, whereas our ACE
is 0.9.34. No model has been retrained in this iteration. Train only
on independent gold profiles, never Novel-1000; separate ranking
improvement from coverage and validate exact changed readings.
