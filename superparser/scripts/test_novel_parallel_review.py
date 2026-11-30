import unittest
from hashlib import sha256
from scripts.novel_parallel_review import context_packet,evidence_packet

class PacketTests(unittest.TestCase):
    def test_blind_reference_and_exact_context(self):
        text="He spoke."
        c={"case_id":"Q3-1","source_text":text,"source_span":[4,13],"book_id":1,
           "whole":{"source_sha256":sha256(text.encode()).hexdigest(),"results":[{"tree":"secret"}]}}
        ref=context_packet(c,"And He spoke. Then.")
        self.assertEqual(ref["target"],text)
        self.assertEqual(ref["context_before"],"And ")
        self.assertEqual(ref["context_after"]," Then.")
        self.assertNotIn("whole",ref)
        self.assertNotIn("secret",str(ref))
        with self.assertRaises(ValueError):
            context_packet(c,"And He wrote. Then.")
    def test_duplicate_readings_retain_provenance(self):
        ref={"target":"He spoke.","source_sha256":"hash"}
        reading={"tree":"tree","mrs":"mrs","derivation":"derivation","quality_flags":[],"native_rank":1}
        native={"source_text":ref["target"],"source_sha256":"hash","results":[reading]}
        obs={"source_text":ref["target"],"source_sha256":"hash"}
        row=evidence_packet(ref,native,native,None,obs)
        self.assertEqual(len(row["candidates"]),1)
        self.assertEqual(len(row["candidates"][0]["origins"]),2)
        with self.assertRaises(ValueError):
            evidence_packet(ref,native,native,None,{"source_text":"different","source_sha256":"hash"})
