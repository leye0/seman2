# Native count-noun enrichment experiment

The 2026-12-01 post-cleanup native run 46734452789 returns 957/1000 native
covered, 43 without a result and 164 opaque first readings. These are not
correctness results. Direct inspection of Q3-591 shows a noun interpreted as a
verbal participle; Q3-939 shows a name interpreted as an adverb. These are
different lexical problems, not evidence for a universal lexical solution.

This experiment adds native ERG count-noun lexical entries only when independent
WordNet 3.0 noun senses and a Wiktionary-derived count-noun plural inventory
agree, and an unambiguous phonological onset is recorded in CMUdict (lemma or
regular plural) or the existing ERG lexicon. It uses the native n_-_c_le type,
not an independent grammar, source-specific override or post-processing rule.
Only a single simple regular plural is included; existing native noun entries
and predicates are not overridden. Some words of interest may therefore remain
uncovered. No benchmark words, IDs or sentences are used in the generator.

Sources:
- https://github.com/delph-in/erg/tree/f017ef8e9237bf7261bd12f605c4fab3d363cc9b (2025 native source)
- https://delph-in.github.io/docs/tools/AceUse/ (native ACE compilation)
- https://delph-in.github.io/docs/erg/ErgLeTypes/ (native lexical types)
- https://wordnet.princeton.edu/ (WordNet 3.0, Princeton University)
- https://github.com/djstrong/nouns-with-plurals/tree/105eb04e9e0c7ee95eca0ed86efa2637698814bc (Wiktionary-derived noun forms; Wiktionary attribution and CC BY-SA apply)
- https://github.com/cmusphinx/cmudict/tree/74790861f652b15e4ac49015a90074ad62a27690
- https://github.com/UniversalDependencies/UD_English-GUM/tree/8e168382a25686ca6253deb7c4ef839494ddb154 (independent annotated dev/test controls)

Both baseline and enriched variants compile the same pinned ERG source with
the same ACE release, run retained tests and the untouched 1000-source
benchmark, and publish the original native responses, candidate inventory,
input checksums and an exact rank-one comparison. A separate diagnostic
checks native predicate/span agreement on independent GUM NOUN annotations.
It is not a correctness score. The generated lexical data is an experimental
artifact and not part of the production grammar. No OpenRouter usage.

No grammatical gain claimed until the resulting whole readings are reviewed.
