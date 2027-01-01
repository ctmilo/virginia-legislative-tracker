import copy
import io
import json
import os
import unittest
from datetime import datetime
from unittest.mock import patch
from urllib.error import HTTPError
from zoneinfo import ZoneInfo

import semantic
import tracker
import assessment
from test_tracker import fixture

RUBRIC=json.loads((tracker.ROOT/"rubric.json").read_text())

def bill_and_docs():
    b=tracker.normalize("20271",fixture())[0][0]
    b["full_text"]={"id":"HB42","status":"Verified current text","content_hash":"b"}
    b["amendment_reviews"]=[]
    return b,{("HB42","HB42"):"The customer shall install managed charging stations for electric vehicles."}

def response(text):
    return [{"topic":t["id"],"objectives":[{"id":c["id"],"relevance":0,"alignment":None,"confidence":0,"evidence":[],"rationale":""} for c in t["criteria"]]} for t in RUBRIC["topics"]]

class SemanticTests(unittest.TestCase):
    def test_daily_and_monthly_allowances(self):
        now=datetime(2027,1,5,7,tzinfo=ZoneInfo("America/New_York"))
        prior={"scoring":{"semantic_day":"2027-01-05","semantic_month":"2027-01","semantic_day_calls":10,"semantic_month_calls":199}}
        self.assertEqual(semantic.budget(prior,12,200,True,now)["semantic_remaining"],1)
        self.assertEqual(semantic.budget(prior,12,200,False,now)["semantic_remaining"],0)
        self.assertEqual(semantic.budget(prior,12,200,True,now.replace(day=6))["semantic_remaining"],1)
        self.assertEqual(semantic.budget(prior,12,200,True,now.replace(month=2))["semantic_remaining"],12)

    def test_missing_key_refreshes_without_call(self):
        b,docs=bill_and_docs()
        with patch.dict(os.environ,{"OPENAI_API_KEY":""}),patch.object(tracker,"semantic_score") as call:
            s=tracker.score_bills([b],{},RUBRIC,12,docs)
        self.assertEqual(s["semantic_status"],"Awaiting OpenAI API key")
        self.assertEqual(s["semantic_attempts"],0)
        call.assert_not_called()

    def test_api_request_and_reply_validation(self):
        b,docs=bill_and_docs();text=docs[("HB42","HB42")]
        raw=response(text)
        payload={"model":semantic.DEFAULT_MODEL,"choices":[{"finish_reason":"stop","message":{"content":json.dumps({"scores":{t["topic"]:{row["id"]:{k:v for k,v in row.items() if k!="id"} for row in t["objectives"]} for t in raw}})}}],"usage":{"prompt_tokens":3000,"completion_tokens":1000}}
        with patch.object(tracker,"urlopen",return_value=io.BytesIO(json.dumps(payload).encode())) as mock:
            scores,usage=tracker.semantic_score(b,RUBRIC,semantic.DEFAULT_MODEL,"fake-test-key",text,"HB42")
        req=mock.call_args.args[0];body=json.loads(req.data)
        self.assertEqual(body["max_completion_tokens"],6500)
        self.assertEqual(body["response_format"]["type"],"json_schema")
        self.assertTrue(body["response_format"]["json_schema"]["strict"])
        self.assertEqual(body["response_format"]["json_schema"]["schema"]["$defs"]["objective"]["properties"]["evidence"]["items"]["enum"],["P0001"])
        self.assertFalse(body["store"])
        self.assertEqual(json.loads(body["messages"][1]["content"])["document_passages"],[{"id":"P0001","text":text}])
        self.assertEqual(usage["input_tokens"],3000)
        self.assertTrue(all(s["method"]==assessment.METHOD for s in scores))

    def test_pending_relevance_and_failed_bills(self):
        self.assertFalse(semantic.candidate([{"score":0}]))
        self.assertTrue(semantic.candidate([{"score":20}]))
        self.assertTrue(semantic.candidate([{"score":0}],True))
        self.assertFalse(semantic.candidate([{"score":100}],True,"Failed"))

    def test_existing_assessment_cached_even_if_paused(self):
        b,docs=bill_and_docs()
        scored=assessment.validate_results(response(docs[("HB42","HB42")]),RUBRIC,docs[("HB42","HB42")],"HB42")
        with patch.dict(os.environ,{"OPENAI_API_KEY":"fake-test-key","OPENAI_MODEL":semantic.DEFAULT_MODEL}),patch.object(tracker,"semantic_score",return_value=(scored,{"input_tokens":3000,"output_tokens":1000})) as call:
            s=tracker.score_bills([b],{},RUBRIC,12,docs)
            self.assertEqual(s["semantic_attempts"],1)
            prev={"bills":[copy.deepcopy(b)],"scoring":s}
            s2=tracker.score_bills([b],prev,RUBRIC,0,{})
            self.assertEqual(s2["semantic_assessed"],1)
            self.assertEqual(s2["semantic_attempts"],0)
            self.assertEqual(call.call_count,1)

    def test_http_error_is_safe_and_specific(self):
        detail={"error":{"type":"insufficient_quota","code":"insufficient_quota","param":None,"message":"Private API credential sk-test-sensitive"}}
        err=HTTPError("https://api.openai.com/v1/chat/completions",429,"Too Many Requests",{},io.BytesIO(json.dumps(detail).encode()))
        diagnostic=semantic.http_diagnostic(err)
        self.assertIn("HTTP 429",diagnostic)
        self.assertIn("code=insufficient_quota",diagnostic)
        self.assertNotIn("sk-test-sensitive",diagnostic)
        err=HTTPError("https://api.openai.com/v1/chat/completions",400,"Bad Request",{},io.BytesIO(json.dumps({"error":{"code":"random-credential","param":"other","message":"sensitive"}}).encode()))
        self.assertEqual(semantic.http_diagnostic(err),"HTTP 400")

    def test_credit_exhaustion_stops_queue_with_safe_status(self):
        b,docs=bill_and_docs()
        b2=copy.deepcopy(b); b2["id"]="HB43"
        docs[("HB43","HB42")]=docs[("HB42","HB42")]
        detail={"error":{"type":"insufficient_quota","code":"credit_balance_exhausted","message":"Do not publish this error message"}}
        err=HTTPError("https://api.openai.com/v1/chat/completions",429,"Too Many Requests",{},io.BytesIO(json.dumps(detail).encode()))
        with patch.dict(os.environ,{"OPENAI_API_KEY":"fake-test-key"}),patch.object(tracker,"semantic_score",side_effect=err) as mock:
            result=tracker.score_bills([b,b2],{},RUBRIC,12,docs)
        self.assertEqual(mock.call_count,1)
        self.assertEqual(result["semantic_errors"],1)
        self.assertIn("code=credit_balance_exhausted",result["semantic_status"])
        self.assertNotIn("Do not publish",result["semantic_status"])

    def test_auth_error_stops_repeated_calls(self):
        b,docs=bill_and_docs();b2=copy.deepcopy(b);b2["id"]="HB43";docs[("HB43","HB42")]=docs[("HB42","HB42")]
        err=HTTPError("https://api.openai.com/v1/chat/completions",401,"Unauthorized",{},None)
        with patch.dict(os.environ,{"OPENAI_API_KEY":"fake-test-key"}),patch.object(tracker,"semantic_score",side_effect=err) as mock:
            s=tracker.score_bills([b,b2],{},RUBRIC,12,docs)
        self.assertEqual(s["semantic_attempts"],1);self.assertEqual(s["semantic_errors"],1)
        self.assertEqual(mock.call_count,1)
        self.assertIn("quota issue",s["semantic_status"])

if __name__=="__main__": unittest.main()


