"""Unit checks for evidence-only audit; no models or downloads."""
import unittest
from scripts.gap_evidence_audit import srl_evidence, gold_rank, native_failure


class EvidenceAuditTests(unittest.TestCase):
    def report(self, arguments, predicate=True):
        return {"alignment": "exact", "tokens": [{"text": t} for t in ["A", "runs", "fast"]],
                "frames": [{"predicates": [{"token_span": [1, 2]}],
                            "arguments": arguments}] if predicate else []}

    def test_distinguish_missing_and_conflicting(self):
        tokens = ["A", "runs", "fast"]
        target = [1, "ARG0", 0]
        for arguments, predicate, expected in [
            ([{"label": "ARG0", "token_span": [0, 1]}], True, "hit"),
            ([{"label": "ARG1", "token_span": [0, 1]}], True, "other_label"),
            ([{"label": "ARG0", "token_span": [2, 3]}], True, "same_label_elsewhere"),
            ([], True, "head_and_label_absent"),
            ([], False, "predicate_absent"),
        ]:
            with self.subTest(expected=expected):
                self.assertEqual(srl_evidence(self.report(arguments, predicate), tokens, target)
                                 ["classification"], expected)

    def test_alignment_fails_closed(self):
        with self.assertRaises(ValueError):
            srl_evidence(self.report([]), ["wrong", "runs", "fast"], [1, "ARG0", 0])

    def test_rank_preserves_alternatives(self):
        w = {"target": {"gold_keys": ["gold"]}, "prediction": {"alternatives":
             [{"lemma_keys": ["other"]}, {"lemma_keys": ["gold"]}]}}
        self.assertEqual(gold_rank(w), 2)
        self.assertEqual(w["prediction"]["alternatives"][0]["lemma_keys"], ["other"])
        w["target"]["gold_keys"] = ["missing"]
        self.assertIsNone(gold_rank(w))

    def test_native_resource_error_remains_native(self):
        row = {"status": "no_analysis_returned", "reused": False,
               "native": {"native_response": {"error": "ran out of RAM while unpacking"}}}
        self.assertEqual(native_failure(row)["native_error"], "ran out of RAM while unpacking")


if __name__ == "__main__":
    unittest.main()
