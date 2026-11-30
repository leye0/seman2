# Validated gap experiments and controlled integration

Runs 46325790165, 46325888833, 46325989819 all completed successfully.
See their comparison artifacts, not just workflow conclusions.

* WSD: 100 disjoint ALLamended targets, 78/100 both, no changed top-1
  or full ranks, maximum absolute score delta 1.40071e-6. CPU two threads,
  190.648 -> 32.610 s (5.846x), peak process RSS 1939204 -> 1137564 KiB.
  Initialization 6.57 -> 11.28 s on separate runners; not a controlled
  initialization comparison. Identical candidate inventory. Enable only
  on the audited CPU/runtime/checkpoint combination, preserve original
  backend via trim_masked_padding=False. No new model or dependencies.
  A second disjoint 100-target slice checks the integrated adapter.
* ACE: expanded chart/unpack limits 2400/3000 MiB recovered 18/33
  diagnostic cases; 12 timeout and 3 RAM failures remain. On 60 disjoint
  UP sentences both modes covered 55, no ranked MRS change on these 55.
  Child peak RSS 1740664 -> 2799180 KiB; diagnostic wall 146.28 -> 284.73 s.
  Unseen wall 23.17 -> 29.35 s (different runners). Coverage is not
  correctness. Keep parse() limits and behavior intact; explicit
  parse_with_resource_retry returns both untouched attempts, and can
  use more live memory (two ACE subprocesses). No automatic selection.
* Existing inventory: 84/101 numeric core common SRL misses have an
  exact mapped role in SemLink or VerbAtlas (75 VA, 43 SL). Gold
  roleset supplied: availability only. 144/325 lexical misses have
  lemma candidates at another POS; 14 surface candidates at same POS;
  173 neither lemma nor surface any POS. No POS repair. All 20 verbal
  WSD misses have VA mapping for both gold and predicted senses.
  Inventory data 1,584,648 bytes; SRL lookup ~2.45 ms total, not inference.

No benchmark based on these diagnostic misses is proof of accuracy gains
on independent annotated text. All new production APIs preserve source
and alternatives. No manual linguistic rules.
