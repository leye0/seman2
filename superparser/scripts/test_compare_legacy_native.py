import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.compare_legacy_native import check_review, digest, load_legacy, load_native


class CompareLegacyNativeTests(unittest.TestCase):
    def test_hash_binding(self):
        a = {"tree": "one", "graph": {"b": 2, "a": 1}}
        b = {"graph": {"a": 1, "b": 2}, "tree": "one"}
        self.assertEqual(digest(a), digest(b))
        self.assertNotEqual(digest(a), digest({"tree": "two"}))

    def test_changed_output_invalidates_only_its_own_review(self):
        r = {"source_sha256": "source",
             "legacy": {"verdict": "plausible", "note": "syntax", "reading_sha256": "old"},
             "erg": {"verdict": "defect", "note": "attachment", "reading_sha256": "new"}}
        match = check_review(r, "source", "old", "different")
        self.assertIsNotNone(match["legacy"])
        self.assertIsNone(match["erg"])
        with self.assertRaises(ValueError):
            check_review(r, "wrong", "old", "new")

    def test_missing_corpus_rejected(self):
        with TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                load_legacy(Path(d))
            with self.assertRaises(ValueError):
                load_native(Path(d))

    def test_null_hash_failure_bound(self):
        r = {"source_sha256": "s",
             "legacy": {"verdict": "unverified", "note": "context", "reading_sha256": "o"},
             "erg": {"verdict": "failure", "note": "no native output", "reading_sha256": None}}
        self.assertEqual(check_review(r, "s", "o", None)["erg"]["verdict"], "failure")
        self.assertIsNone(check_review(r, "s", "o", "new-result")["erg"])


if __name__ == "__main__":
    unittest.main()
