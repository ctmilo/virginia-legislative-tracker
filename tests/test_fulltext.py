import base64, copy, json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import fulltext, tracker
from test_tracker import fixture, RUBRIC

BILL="<html><body><p>The State Corporation Commission shall adopt managed charging and time-of-use rates for electric vehicle charging infrastructure in multifamily housing.</p></body></html>"
AMEND="<html><body><p>Strike line 21 and insert: a utility shall not impose a direct transfer trip fee on a behind-the-meter battery meeting IEEE 1547 interconnection standards.</p></body></html>"

def payload(html, idkey, ident):
    return {idkey:ident,"bill_id":123,"mime":"text/html","doc":base64.b64encode(html.encode()).decode()}

def fake_call(self,op,**kwargs):
    self.calls+=1
    if op=="getSessionList": return {"sessions":[{"session_id":12,"year_start":2027,"year_end":2027,"special":0}]}
    if op=="getMasterListRaw": return {"masterlist":{"0":{"bill_id":123,"number":"HB 42","change_hash":"xyz"}}}
    if op=="getBill":
        return {"bill":{"bill_number":"HB42","bill_id":123,"texts":[{"doc_id":3,"state_link":"https://lis.virginia.gov/bill-details/20271/HB42/text/HB42","url":"https://legiscan.com/VA/text/HB42/id/3"}],"amendments":[{"amendment_id":5,"state_link":"https://lis.virginia.gov/bill-details/20271/HB42/text/HB42AHC1","url":"https://legiscan.com/VA/amendment/HB42/id/5","adopted":0}]}}
    if op=="getBillText": return {"text":payload(BILL,"doc_id",3)}
    if op=="getAmendment": return {"amendment":payload(AMEND,"amendment_id",5)}
    raise AssertionError(op)

class FullTextTests(unittest.TestCase):
    def test_exact_match_only(self):
        b=tracker.normalize("20271",fixture())[0][0]
        self.assertTrue(fulltext.source_matches({"state_link":"https://lis.virginia.gov/bill-details/20271/HB42/text/HB42"},b,"HB42"))
        self.assertFalse(fulltext.source_matches({"state_link":"https://lis.virginia.gov/bill-details/20261/HB42/text/HB42"},b,"HB42"))
        self.assertFalse(fulltext.source_matches({"state_link":"https://lis.virginia.gov/bill-details/20271/HB42/text/HB42S1"},b,"HB42"))
        self.assertFalse(fulltext.source_matches({"state_link":"https://evil.example/bill-details/20271/HB42/text/HB42"},b,"HB42"))

    def test_bill_and_amendment_are_separate(self):
        bills,_,_=tracker.normalize("20271",fixture())
        with tempfile.TemporaryDirectory() as tmp,patch.object(fulltext.Client,"call",fake_call):
            texts,stats=fulltext.enrich(bills,"20271",{},"fake",tmp,250)
            self.assertEqual(stats["verified_bills"],1)
            self.assertEqual(stats["verified_amendments"],1)
            self.assertEqual(len(texts),2)
            tracker.score_bills(bills,{},RUBRIC,0,texts)
            b=bills[0]
            self.assertEqual(b["best_topic"],"transport")
            a=b["amendment_reviews"][0]
            self.assertEqual(max(a["scores"],key=lambda x:x["score"])["topic"],"interconnection")
            self.assertTrue(all(x["alignment"] is None for x in a["scores"]))
            self.assertFalse(any("direct transfer trip" in q for x in b["scores"] for q in x["evidence"]))
            self.assertEqual(a["adopted"],0)
            self.assertTrue(all("Full-text" in s["method"] for s in b["scores"]))
            self.assertNotIn("text",b["full_text"])
            self.assertNotIn("sha",b["full_text"]["documents"][0])

    def test_html_preserves_changes(self):
        p=payload("<html><p>Proposed change of sufficient length: <del>shall require a fee</del><ins>shall waive a fee</ins> from the public utility.</p></html>","doc_id",3)
        text=fulltext.extract_document(p)
        self.assertIn("[DELETED:",text);self.assertIn("[INSERTED:",text)

    def test_failed_precedes_carryover(self):
        self.assertEqual(tracker.state_status({"Carried_over":"Y","Failed":"Y"}),"Failed")

    def test_no_key_is_summary_fallback(self):
        bills,_,_=tracker.normalize("20271",fixture())
        with tempfile.TemporaryDirectory() as tmp:
            texts,stats=fulltext.enrich(bills,"20271",{},"",tmp,250)
        tracker.score_bills(bills,{},RUBRIC,0,texts)
        self.assertEqual(stats["verified_bills"],0)
        self.assertEqual(bills[0]["full_text"]["status"],"Not retrieved")
        self.assertTrue(all(x["alignment"] is None for x in bills[0]["scores"]))

if __name__=="__main__": unittest.main()
