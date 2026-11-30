import unittest
from unittest.mock import patch
from seman_parser import Parser

class SourceAdapterTests(unittest.TestCase):
    def test_split_speech_is_exposed_without_stitching_or_rewriting(self):
        text='"Come here," said John, "and sit down."'
        calls=[]
        def parse(s):
            calls.append(s)
            return {"source_text":s,"status":"no_analysis_returned","results":[]}
        with patch.object(Parser,"parse",side_effect=parse):
            out=Parser("unused").parse_paragraph(text)
        unit=out["units"][0]
        self.assertEqual(calls[0],text)
        self.assertEqual(unit["whole"]["status"],"no_analysis_returned")
        self.assertTrue(unit["component_analyses"])
        for item in unit["component_analyses"]:
            a,b=item["unit_span"]
            self.assertEqual(text[a:b],item["analysis"]["source_text"])
        self.assertTrue(any(p["function"]=="split_direct_speech_turn" for p in unit["source_constituents"]))

    def test_unclosed_quote_is_exposed_but_not_parsed(self):
        with patch.object(Parser,"parse") as parse:
            out=Parser("unused").parse_paragraph('"Come here.')
        parse.assert_not_called()
        self.assertEqual(out["units"][0]["status"],"requires_source_review")

    def test_whole_only_does_not_parse_components(self):
        with patch.object(Parser,"parse",return_value={"status":"no_analysis_returned"}) as parse:
            out=Parser("unused").parse_paragraph('"Come here," said John.',parse_components=False)
        parse.assert_called_once()
        self.assertEqual(out["units"][0]["component_analyses"],[])

    def test_explicit_limits_preserve_default(self):
        self.assertIn("--max-chart-megabytes=1200",Parser("unused").options)
        self.assertIn("--max-unpack-megabytes=3000",Parser("unused",unpack_megabytes=3000).options)
        with self.assertRaises(ValueError):
            Parser("unused",chart_megabytes=0)

    def test_resource_retry_preserves_native_attempts(self):
        initial={"status":"no_analysis_returned","results":[],
                 "native_response":{"error":"ran out of RAM while building forest"}}
        recovered={"status":"has_native_analysis","results":[{"mrs":"native"}],"native_response":{}}
        with patch.object(Parser,"parse",side_effect=[initial,recovered]) as parse, \
             patch.object(Parser,"__enter__",autospec=True,side_effect=lambda self:self), \
             patch.object(Parser,"__exit__",return_value=None):
            report=Parser("unused").parse_with_resource_retry("Exact sentence.")
        self.assertEqual([x["analysis"] for x in report["attempts"]],[initial,recovered])
        self.assertEqual([x.args for x in parse.call_args_list],[("Exact sentence.",),("Exact sentence.",)])
        self.assertIn("--max-chart-megabytes=2400",report["attempts"][1]["options"])
        self.assertIn("--timeout=10",report["attempts"][0]["options"])
        self.assertIn("--timeout=20",report["attempts"][1]["options"])

    def test_no_retry_for_unexplained_failure_or_existing_reading(self):
        for status,error in [("no_analysis_returned",None),("has_native_analysis","ran out of RAM while unpacking")]:
            initial={"status":status,"results":[],"native_response":{"error":error}}
            with patch.object(Parser,"parse",return_value=initial) as parse:
                report=Parser("unused").parse_with_resource_retry("Exact sentence.")
            parse.assert_called_once()
            self.assertEqual(len(report["attempts"]),1)

    def test_paragraph_resource_retry_exposes_success_without_overwriting_attempts(self):
        a={"status":"no_analysis_returned","results":[]}
        b={"status":"has_native_analysis","results":[{"native_rank":1}]}
        attempts={"attempts":[{"analysis":a},{"analysis":b}]}
        with patch.object(Parser,"parse_with_resource_retry",return_value=attempts) as retry:
            unit=Parser("unused").parse_paragraph("The dog barks.",parse_components=False,resource_retry=True)["units"][0]
        retry.assert_called_once_with("The dog barks.")
        self.assertIs(unit["whole"],b)
        self.assertEqual(unit["whole_resource_attempts"]["selected_attempt"],2)
        self.assertIs(unit["whole_resource_attempts"]["attempts"][0]["analysis"],a)

    def test_unsuccessful_retry_retains_initial(self):
        a={"status":"no_analysis_returned","results":[]}
        b={"status":"no_analysis_returned","results":[]}
        with patch.object(Parser,"parse_with_resource_retry",return_value={"attempts":[{"analysis":a},{"analysis":b}]}):
            unit=Parser("unused").parse_unit("The dog barks.",[],parse_components=False,resource_retry=True)
        self.assertIs(unit["whole"],a)
        self.assertEqual(unit["whole_resource_attempts"]["selected_attempt"],1)

    def test_retry_timeout_validation(self):
        with patch.object(Parser,"parse") as parse:
            with self.assertRaises(ValueError):
                Parser("unused").parse_with_resource_retry("Exact sentence.",retry_timeout=5)
            parse.assert_not_called()
