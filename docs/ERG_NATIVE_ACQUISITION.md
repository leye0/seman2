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
