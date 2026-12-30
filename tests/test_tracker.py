import copy
import json
import tempfile
import unittest
from pathlib import Path
import tracker
import opposition

RUBRIC = json.loads((tracker.ROOT / "rubric.json").read_text())

def fixture():
    feeds={k:[] for k in tracker.FEEDS}
    feeds["BILLS"]=[{"Bill_id":"HB00042","Bill_description":"Electric vehicle charging infrastructure.","Patron_id":"H1","Patron_name":"Example","Introduction_date":"12/20/2026","Full_text_doc1":"HB42","Full_text_date1":"12/20/2026","Last_house_committee_id":"H01","Last_house_action":"Referred","Last_house_action_date":"12/21/2026","Carried_over":"N"}]
    feeds["MEMBERS"]=[{"MBR_MBRNO":"H1","MBR_NAME":"Example Patron","MBR_HOU":"H"},{"MBR_MBRNO":"H2","MBR_NAME":"Example Cosponsor","MBR_HOU":"H"}]
    feeds["COMMITTEES"]=[{"COM_COMNO":"H01","COM_NAME":"Example Committee","CHAMBER":"H"}]
    feeds["COMMITTEEMEMBERS"]=[{"CMB_COMNO":"H01","CMB_MBRNO":"H1"}]
    feeds["SUBCOMMITTEES"]=[{"COMMITTEE_NUMBER":"H01","SUBCOMMITTEE_NUMBER":"001","SUBCOMMITTEE_NAME":"Energy"}]
    feeds["SUBCOMMITTEEMEMBERS"]=[{"COMMITTEE_NUMBER":"H01","SUBCOMMITTEE_NUMBER":"001","MEMBER_NUMBER":"H2"}]
    feeds["HISTORY"]=[{"Bill_id":"HB42","History_date":"12/21/2026","History_description":"H Assigned EX sub: Energy","History_refid":"001"}]
    feeds["SUMMARIES"]=[{"SUM_BILNO":"HB0042","SUMMARY_DOCID":"HB42S","SUMMARY_TYPE":"SUMMARY AS INTRODUCED","SUMMARY_TEXT":"<b>Electric vehicle charging infrastructure.</b> Provides access to managed charging stations in multifamily housing."}]
    feeds["SPONSORS"]=[{"BILL_NUMBER":"HB42","MEMBER_ID":"H1","MEMBER_NAME":"Example Patron","PATRON_TYPE":"1 - Chief Patron"},{"BILL_NUMBER":"HB42","MEMBER_ID":"H2","MEMBER_NAME":"Example Cosponsor","PATRON_TYPE":"2 - Co-patron"}]
    feeds["SUBDOCKET"]=[{"Com_no":"H01","Sub_no":"001","Doc_date":"01/15/2027","Bill_no":"HB42"}]
    feeds["AMENDMENTS"]=[{"BILL_NUMBER":"HB42","TXT_DOCID":"HB42AHC1"}]
    return feeds

class TrackerTests(unittest.TestCase):
    def test_normalize_and_join(self):
        bills,committees,subs=tracker.normalize("20271",fixture())
        b=bills[0]
        self.assertEqual(b["id"],"HB42")
        self.assertEqual(b["chief_patron"],"Example Patron")
        self.assertEqual(len(b["sponsors"]),2)
        self.assertEqual(b["summary"]["text"],"Electric vehicle charging infrastructure. Provides access to managed charging stations in multifamily housing.")
        self.assertEqual(b["dockets"][0]["subcommittee"],"Energy")
        self.assertEqual(b["subcommittee_assignments"][0]["source"],"History.csv (historical assignment)")
        self.assertEqual(b["amendments"][0]["id"],"HB42AHC1")
        self.assertEqual(subs["H01:001"]["members"][0]["name"],"Example Cosponsor")

    def test_relevance_is_not_direction(self):
        b=tracker.normalize("20271",fixture())[0][0]
        scores=tracker.screen(b,RUBRIC)
        best=max(scores,key=lambda x:x["score"])
        self.assertEqual(best["topic"],"transport")
        self.assertGreaterEqual(best["score"],55)
        self.assertEqual(best["direction"],"Unclear")
        self.assertEqual(len(scores),5)

    def test_amendment_change_and_status_change_separate(self):
        f=fixture()
        b=tracker.normalize("20271",f)[0]
        tracker.derive_changes(b,{},"2026-12-29T12:00:00Z")
        self.assertEqual(b[0]["change"],"Baseline")
        prior={"bills":copy.deepcopy(b),"changes":[]}
        f["AMENDMENTS"].append({"BILL_NUMBER":"HB42","TXT_DOCID":"HB42AHC2"})
        new=tracker.normalize("20271",f)[0]
        events=tracker.derive_changes(new,prior,"2026-12-30T12:00:00Z")
        self.assertEqual(new[0]["change"],"Text / amendment / summary changed")
        self.assertEqual(events[-1]["new_amendments"],["HB42AHC2"])
        prior={"bills":copy.deepcopy(new),"changes":events}
        f["HISTORY"].append({"Bill_id":"HB42","History_date":"12/30/2026","History_description":"New referral action","History_refid":""})
        latest=tracker.normalize("20271",f)[0]
        tracker.derive_changes(latest,prior,"2026-12-31T12:00:00Z")
        self.assertEqual(latest[0]["change"],"Legislative activity")

    def test_no_summary_is_not_semantic(self):
        f=fixture()
        f["SUMMARIES"]=[]
        b=tracker.normalize("20271",f)[0][0]
        self.assertFalse(b["summary"]["available"])
        self.assertTrue(all(s["basis"]=="Title only" for s in tracker.screen(b,RUBRIC)))

    def test_opposition_confirmed_is_session_and_version_specific(self):
        b=tracker.normalize("20271",fixture())[0][0]
        b.update(id="SB852",session="20271",versions=[{"id":"SB852","date":"2026-11-09"}])
        b["summary"]["text"]="Directs DEQ to suspend the Commonwealth's participation in RGGI."
        b["scores"]=tracker.screen(b,RUBRIC)
        self.assertEqual(opposition.assess(b,{}, {})["status"],"Confirmed opposition")
        b["versions"].append({"id":"SB852S1","date":"2027-01-16"})
        self.assertEqual(opposition.assess(b,{}, {})["status"],"Review required")
        b.update(session="20281",versions=[{"id":"SB852","date":"2026-11-09"}])
        self.assertEqual(opposition.assess(b,{}, {})["status"],"Review required")

    def test_opposition_candidate_is_separate_from_relevance(self):
        b=tracker.normalize("20271",fixture())[0][0]
        b["title"]="Electric utilities; repeals renewable energy portfolio standard program requirements."
        b["summary"]["text"]=""
        tracker.score_bills([b],{},RUBRIC,0)
        self.assertEqual(b["opposition"]["status"],"Review required")
        self.assertTrue(all(s["alignment"] is None for s in b["scores"]))
        b["title"]="Electric utilities; renewable energy portfolio standard eligible sources."
        tracker.score_bills([b],{},RUBRIC,0)
        self.assertEqual(b["opposition"]["status"],"Not flagged")

    def test_verified_amendment_only_flag_and_cache(self):
        b=tracker.normalize("20271",fixture())[0][0]
        b["scores"]=tracker.screen(b,RUBRIC)
        b["full_text"]={"id":"HB42","status":"Verified current text","content_hash":"b"}
        b["amendment_reviews"]=[{"id":"HB42AHC1","status":"Verified amendment text","content_hash":"a","url":b["url"]}]
        docs={("HB42","HB42"):"This bill shall establish charging stations.",
              ("HB42","HB42AHC1"):"Repeals renewable energy portfolio standard program requirements."}
        result=opposition.assess(b,{},docs)
        self.assertEqual(result["status"],"Review required")
        self.assertEqual(result["findings"][0]["basis"],"Proposed amendment candidate")
        b["opposition"]=result
        self.assertEqual(opposition.assess(b,copy.deepcopy(b),{})["status"],"Review required")
        prior=copy.deepcopy(b);b["amendment_reviews"][0]["content_hash"]="changed"
        self.assertEqual(opposition.assess(b,prior,{})["status"],"Not flagged")

    def test_deleted_clause_is_not_an_opposition_lead(self):
        self.assertEqual(opposition.scan("[DELETED: Repeals renewable energy portfolio standard program requirements.]","Verified full-text candidate","HB42",""),[])

    def test_database_rows(self):
        bills,committees,subs=tracker.normalize("20271",fixture())
        tracker.derive_changes(bills,{},"2026-12-29T12:00:00Z")
        tracker.score_bills(bills,{},RUBRIC,0)
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/"test.sqlite"
            tracker.make_database({"bills":bills,"committees":committees,"subcommittees":subs,"changes":[],"feeds":[]},path)
            import sqlite3
            c=sqlite3.connect(path)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM scores").fetchone()[0],5)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM sponsors").fetchone()[0],2)
            self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0],"ok")
            c.close()

if __name__=="__main__": unittest.main()
