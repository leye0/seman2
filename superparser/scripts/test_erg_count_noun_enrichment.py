import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from scripts.erg_count_noun_enrichment import native_index, candidates, annotated_examples

class CountNounEnrichmentTests(unittest.TestCase):
    def test_native_inventory_and_conservative_merge(self):
        with TemporaryDirectory() as root:
            p=Path(root)/"lex.tdl"
            p.write_text('book_n1 := n_-_c_le &\n [ ORTH < "book" >, SYNSEM.PHON.ONSET con ].\n'
                         'dance_v1 := v_-_le &\n [ ORTH < "dance" >, SYNSEM [ PHON.ONSET con ] ].\n'
                         'red_fox_n1 := n_-_c_le &\n [ ORTH < "red", "fox" > ].\n')
            nouns,onsets,ids=native_index([p])
            self.assertEqual(nouns,{"book"})
            self.assertEqual(onsets["dance"],{"con"})
            self.assertIn("red_fox_n1",ids)
        wn={k:{("123","06")} for k in ("book","dance","rune","mouse","ambiguous","unknown","existing")}
        plurals={"book":{"books"},"dance":{"dances"},"rune":{"runes"},"mouse":{"mice"},
                 "ambiguous":{"ambiguouss"},"unknown":{"unknowns"},"existing":{"existings"}}
        cmu={"rune":{"con"},"ambiguous":{"con","voc"},"existing":{"voc"}}
        rows,skips=candidates(wn,plurals,cmu,nouns,onsets,ids,{"_existing_n_1"})
        self.assertEqual([r["lemma"] for r in rows],["dance","rune"])
        self.assertEqual(skips["already_native_noun"],1)
        self.assertEqual(skips["no_unambiguous_onset"],2)
        self.assertEqual(skips["non_simple_plural_or_multiple_forms"],1)
        self.assertEqual(skips["existing_identifier_or_predicate"],1)

    def test_ud_exact_offsets(self):
        with TemporaryDirectory() as root:
            p=Path(root)/"sample.conllu"
            p.write_text("# sent_id = x\n# text = Two runes.\n"
                         "1\tTwo\ttwo\tNUM\t_\t_\t2\tnummod\t_\t_\n"
                         "2\trunes\trune\tNOUN\t_\tNumber=Plur\t0\troot\t_\tSpaceAfter=No\n"
                         "3\t.\t.\tPUNCT\t_\t_\t2\tpunct\t_\t_\n")
            rows=annotated_examples([p],[{"lemma":"rune","predicate":"_rune_n_1"}])
            self.assertEqual(rows[0]["targets"][0]["span"],[4,9])

if __name__=="__main__":
    unittest.main()
