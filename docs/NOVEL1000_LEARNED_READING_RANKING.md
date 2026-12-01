# Learned whole-reading selection

The lexical bridge retrieves 149,586 publisher spellings (64,825 multiword),
11,597 source matches, 239,265 native EP overlap links. These are candidate
observations, not automatic evidence of correctness. The independent
semantic convergence experiment (46347588026) showed 70.64% head-pair F1
with learned joint evidence, but that does not solve whole-source grammar.

This experiment learns to rank complete native ERG readings. Train a fixed
Ridge regression on 240 NLTK Treebank sources, evaluate on 100 sources from
disjoint files and disjoint source hashes. Reconstruct texts from the
published terminal sequences solely for this external experiment; remove
PTB empty-category annotations, detokenize via NLTK. No changes to frozen
literary sources. Exact overlap with Novel rejected before training.
The target is unlabeled constituent bracket F1 from the independent
annotation, not full grammar correctness. Each source has equal weight.
Features use native rank/flags, HanLP bracket observations and lexical
bridge links to actual WordNet/PropBank matches. Compare native first,
existing unsupervised HanLP overlap, learned without lexical evidence and
learned with lexical evidence; oracle is descriptive only. No test-driven
threshold or feature selection, no handwritten grammar rules.

Replay the trained models on all 1000 original evidence packets, selecting
within one native provider's readings, retaining original ranks and full
scores, binding suggestions to source/reading hashes. Explicit unverified
verdict for every case; use later independent audits before promotion.
No production default change or new paid model calls. Learned coefficients
are plain JSON; reusable select() never mutates inputs. The experiment
is independent of Novel and file-disjoint, but training overlap of upstream
engines is unknown. Models are not deployed by this commit.
