# Lexical inventory interoperability

The 1000-case MiMo diagnostic report is artifact 15523484097. It has 958
structurally valid reports and 42 missing. Its 813 failure labels cannot be
interpreted as missing native analysis; only 34 cases lack a native candidate
in the diagnostic fallback. Multiple reports explicitly describe correct
analyses or merely differing conventions as errors. Treat diagnoses as
investigation leads, not gold. Repeated lexical-inventory suggestions
involve greetings, multiword nouns, particles, adverb categories and valency.

Previously Knowledge queried only individual spaCy alphabetic tokens and
PropBank exposed only exact roleset IDs. This change makes full published
WordNet lemma spellings and all PropBank aliases (with POS and roleset IDs)
available to HanLP. Match exact contiguous surface or provider-lemma
sequences, including multiword entries; preserve ambiguity and token spans.
Prefix search is derived entirely from publisher inventories. No target-
specific lists, manually defined expressions or POS/argument rules.
Exact source anchors link lexical entries to constituency nodes and every
native MRS reading, distinguishing exact span, containment and partial
overlap. No assumption that overlapping senses or roles are equivalent.
When existing Knowledge is enabled, query its native VerbNet and FrameNet
adapters on matched lexical spellings. All original provider outputs remain.

CLI: --syntax --lexical-bridge [--propbank-frames VERIFIED_DIRECTORY]
and optional --knowledge for further inventory links. Requires local
WordNet corpus and existing native dependencies, no OpenRouter requests.
Source drift fails; malformed HanLP structure is explicitly reported
instead of inventing a repair. PropBank checkout is verified by pinned
publisher commit/blob hashes. Tests use an independent phrasal verb fixture
and actual WordNet; replay all 1000 frozen observations. Report actual
retrieved inventory entries and span links, not improvements in grammatical
correctness. Next step evaluate candidate selection against independent
annotations; never substitute these raw matches for a grammar judgment.
