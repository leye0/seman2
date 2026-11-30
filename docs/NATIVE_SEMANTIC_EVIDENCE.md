# Native semantic evidence API

- `PropBank(directory)` reads the explicit local checkout of
  [PropBank Frames v3.1](https://github.com/propbank/propbank-frames/tree/ccafedadc65bbb73e8b0dfff47ade8bf4ae7db3e).
  No runtime network. Requires Git to verify the pinned HEAD and every
  tracked frame and LICENSE against the Git object IDs. Retains all XML
  roleset attributes, elements, text, examples and duplicates. Exact
  `lookup(roleset_id)` does not predict rolesets. The data remain external
  under CC BY-SA 4.0; retain upstream attribution and license if sharing.
  Checkout: `git clone https://github.com/propbank/propbank-frames.git propbank`;
  `git -C propbank checkout ccafedadc65bbb73e8b0dfff47ade8bf4ae7db3e`.
- `native_graphs(analysis)` exposes existing MRS by native rank and
  original source hash. EPs retain exact labels, arguments, intrinsic
  variables, spans; HCONS and ICONS are distinct. `native_edges` exposes
  exact variable, label and HCONS endpoints; `native_paths` exposes
  one- or two-edge directed structural paths. No rewrite, role assignment,
  claim that MRS ARG1 is PropBank ARG1, or cross-reading stitching.

The preceding audit found native direct edges for 116/247 jointly missed
SRL relations (71 at rank 1), and official definitions for 101/101
numeric core misses. PropBank added 17 definitions without an existing
SemLink/VerbAtlas mapping. These were gold-anchored observations, not
predictions. The new head-pair benchmark must count both matched and
unmatched candidates, including the cost of unions across readings.
