import unittest
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from scripts.erg_native_acquisition import supported, upstream_rows

class NativeAcquisitionTests(unittest.TestCase):
    def test_closed_class_and_homographs(self):
        lemmas={"a":Counter(NOUN=10),"lead":Counter(NOUN=2,VERB=6),
                "rare":Counter(ADJ=1)}
        forms={"lead":Counter(NOUN=2,VERB=6),"leading":Counter(VERB=5)}
        self.assertFalse(supported("a","NOUN",{"d_-_sg_le"},lemmas,forms)[0])
        self.assertTrue(supported("lead","NOUN",{"v_np_le"},lemmas,forms)[0])
        self.assertFalse(supported("lead","NOUN",{"v_np_le"},lemmas,forms,("leading",))[0])
        self.assertFalse(supported("rare","NOUN",set(),lemmas,forms)[0])
        self.assertTrue(supported("unknownword","NOUN",set(),lemmas,forms)[0])

    def test_upstream_alias_and_unique_entry(self):
        with TemporaryDirectory() as root:
            source=Path(root)
            (source/"letypes-wn-noun.tdl").write_text(
                "\n".join(f"n_type_{i}_le := n_-_c_lexent." for i in range(110))+"\n")
            def entry(name,word,pred):
                return f'{name} := n_type_0_le &\n"""definition"""\n [ ORTH < "{word}" >,\n SYNSEM [ LKEYS.KEYREL.PRED "{pred}_rel", PHON.ONSET con ] ].\n'
            (source/"lex-new.tdl").write_text(entry("one","rune","_rune_n_test")+
                entry("two","duplicate","_duplicate_n_1")+entry("three","duplicate","_duplicate_n_2")+
                entry("four","existing","_existing_n_test"))
            native=({"existing":{"n_-_c_le"}},{"n_-_c_le":{"ARG0 x { IND + }"}},
                    set(),{},{"n_-_c_lexent":{"n_-_c_le"}})
            rows,reason=upstream_rows(None,source,native,{"rune":Counter(NOUN=1),
                "duplicate":Counter(NOUN=1)}, {})
            self.assertEqual([r["lemma"] for r in rows],["rune"])
            self.assertEqual(rows[0]["type"],"n_-_c_le")
            self.assertIsNone(rows[0]["signature"])
            self.assertEqual(reason["multiple_upstream_entries"],2)

if __name__=="__main__":
    unittest.main()
