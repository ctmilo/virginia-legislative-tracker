import copy,json,unittest
import assessment
import tracker
from test_tracker import fixture

RUBRIC=json.loads((tracker.ROOT/"rubric.json").read_text())

def objective(id,weight,relevance,alignment,confidence=100):
    return {"id":id,"weight":weight,"name":id,"relevance":relevance,"alignment":alignment,"confidence":confidence,"evidence":["text"] if relevance else []}

class ObjectiveTests(unittest.TestCase):
    def test_rubric_valid(self):
        assessment.validate_rubric(RUBRIC)
        self.assertEqual(sum(len(t["criteria"]) for t in RUBRIC["topics"]),36)

    def test_piecemeal_full_alignment_not_full_coverage(self):
        rows=[objective("cost",14,4,100),objective("other",86,0,None)]
        s=assessment.aggregate("data-centers",rows,"HB42")
        self.assertEqual((s["score"],s["alignment"],s["coverage"],s["direction"]),(100,100,14,"Advances"))

    def test_opposition_and_mixed(self):
        rows=[objective("a",14,4,-100),objective("b",86,0,None)]
        s=assessment.aggregate("data-centers",rows,"HB42")
        self.assertEqual((s["alignment"],s["coverage"],s["direction"]),(-100,14,"Opposes"))
        rows[1]=objective("b",86,3,100,50)
        s=assessment.aggregate("data-centers",rows,"HB42")
        self.assertEqual((s["alignment"],s["coverage"],s["direction"],s["confidence"]),(72,100,"Mixed",50))

    def test_uncertainty_and_no_addressed_objective(self):
        s=assessment.aggregate("data-centers",[objective("a",14,4,None,25),objective("b",86,3,100)],"HB42")
        self.assertIsNone(s["alignment"]); self.assertEqual(s["coverage"],100)
        s=assessment.aggregate("data-centers",[objective("a",14,1,None),objective("b",86,0,None)],"HB42")
        self.assertIsNone(s["alignment"]); self.assertEqual(s["coverage"],0)

    def test_source_passages_resolve_without_generated_quotations(self):
        source=" ".join(["A statute contains a real provision."]*80)
        passages=assessment.document_passages(source)
        self.assertEqual(" ".join(x["text"] for x in passages),source)
        self.assertTrue(all(len(x["text"])<=600 for x in passages))
        raw=[{"topic":"data-centers","objectives":[{"id":"cost","relevance":4,"evidence":["P0002"]}]}]
        resolved=assessment.resolve_evidence(raw,passages)
        self.assertEqual(resolved[0]["objectives"][0]["evidence"],[passages[1]["text"]])
        bad=[{"topic":"data-centers","objectives":[{"id":"cost","relevance":4,"evidence":["P9999"]}]}]
        with self.assertRaisesRegex(assessment.ValidationError,"Invalid evidence passage ID"):
            assessment.resolve_evidence(bad,passages)

    def test_response_structure_requires_all_objectives(self):
        schema=assessment.response_schema(RUBRIC,[{"id":"P0001","text":"first"},{"id":"P0002","text":"second"}])
        expected={t["id"]:{c["id"] for c in t["criteria"]} for t in RUBRIC["topics"]}
        topics=schema["properties"]["scores"]["properties"]
        self.assertEqual(set(topics),set(expected))
        self.assertEqual(schema["$defs"]["objective"]["properties"]["evidence"]["items"]["enum"],["P0001","P0002"])
        for tid,obj in topics.items():
            self.assertEqual(set(obj["required"]),expected[tid])
            self.assertFalse(obj["additionalProperties"])
        with self.assertRaises(assessment.ValidationError):
            assessment.unpack_response({"scores":{}},RUBRIC)

    def test_validation_exact_evidence_and_weak_confidence(self):
        raw=[{"topic":t["id"],"objectives":[{"id":c["id"],"relevance":0,"alignment":None,"confidence":0,"evidence":[],"rationale":""} for c in t["criteria"]]} for t in RUBRIC["topics"]]
        x=raw[0]["objectives"][0]
        x.update(relevance=4,alignment=4,confidence=1,evidence=["The customer shall pay."])
        s=assessment.validate_results(raw,RUBRIC,"The customer shall pay.","HB42")[0]
        self.assertIsNone(s["alignment"]);self.assertEqual(s["coverage"],14)
        x.update(confidence=4)
        self.assertEqual(assessment.validate_results(raw,RUBRIC,"The customer shall pay.","HB42")[0]["alignment"],100)
        x.update(evidence=["Invented quotation."])
        with self.assertRaisesRegex(assessment.ValidationError,"Evidence not found in source"): assessment.validate_results(raw,RUBRIC,"The customer shall pay.","HB42")

    def test_rule_screen_never_claims_alignment_or_coverage(self):
        scores=tracker.screen_document("A data center shall pay its incremental cost.",RUBRIC,"HB42")
        s=next(x for x in scores if x["topic"]=="data-centers")
        self.assertEqual(s["score"],75)
        self.assertEqual(s["candidate_weight"],14)
        self.assertIsNone(s["coverage"]); self.assertIsNone(s["alignment"])

    def test_cached_bill_and_separate_amendment(self):
        b=tracker.normalize("20271",fixture())[0][0]
        b["full_text"]={"id":"HB42","status":"Verified current text","content_hash":"b"}
        b["amendment_reviews"]=[{"id":"HB42AHC1","status":"Verified amendment text","content_hash":"a","url":b["url"]}]
        docs={("HB42","HB42"):"An electric vehicle charging station shall support managed charging.",
              ("HB42","HB42AHC1"):"A data center shall pay its incremental cost."}
        tracker.score_bills([b],{},RUBRIC,0,docs)
        saved=copy.deepcopy(b);b["version_hash"]="new amendment"
        tracker.score_bills([b],{"bills":[saved]},RUBRIC,0,{})
        self.assertEqual(b["scores"],saved["scores"])
        self.assertEqual(b["amendment_reviews"][0]["scores"],saved["amendment_reviews"][0]["scores"])
        self.assertEqual(max(b["scores"],key=lambda s:s["score"])["topic"],"transport")
        self.assertEqual(max(b["amendment_reviews"][0]["scores"],key=lambda s:s["score"])["topic"],"data-centers")

if __name__=="__main__": unittest.main()


