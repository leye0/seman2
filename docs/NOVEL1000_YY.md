# Native alternate token-lattice recovery (experimental)

Two observed recovered failures (Q3-97, Q3-772) include ACE preprocessing
tokens crossing an incise boundary. Several of the 33 unexplained
zero-result cases are short and return immediately; extra RAM did not help.
Test official ACE YY mode (-y) with original character offsets, using the
existing pinned spaCy tokenizer and PTB POS predictions.

References: https://delph-in.github.io/docs/tools/AceUse/#yy-input-mode
and https://github.com/delph-in/pydelphin/blob/v1.11.0/delphin/tokens.py.

Three independent modes on the same 107 sources as memory recovery:
native initial lattice verbatim (control for YY representation), native
lattice augmented only at exact matching source spans with a different
observed spaCy tag (equal total mass per provider, not calibrated), and a
separate exact spaCy token sequence with one-best native spaCy tags.
These are research hypotheses, not production lexical overrides. Original
text and original native results stay separate. YY input is explicitly
recorded, not misrepresented as source. MRS character offsets checked
against original bounds; bounds alone do not prove correct anchoring.
No source rewriting, hand-built grammar or production selection.
