import unittest
from scripts.novel_fallback_replay import rescue

class FallbackTests(unittest.TestCase):
    def test_no_replace_covered(self):
        old={"results":[{}],"status":"has_native_analysis"}
        self.assertIs(rescue(old,{},None)[0],old)
    def test_retry_then_yy(self):
        old={"results":[],"status":"no_analysis_returned"}
        good={"results":[{}],"status":"has_native_analysis"}
        yy={"invalid_offsets":[],"native_yy_response":good}
        self.assertEqual(rescue(old,good,yy),(good,"retry"))
        self.assertEqual(rescue(old,old,yy),(good,"augmented_yy"))
        yy["invalid_offsets"]=[1]
        self.assertEqual(rescue(old,old,yy),(old,"original"))
