"""Objective-level evaluation and deterministic aggregation.

A high relevance score is not a position. The denominator for alignment is
only the materially addressed objectives; coverage uses the entire topic.
"""
import re

METHOD = "Semantic full-text assessment"

def validate_rubric(rubric):
    if len(rubric["topics"]) != 5 or len({t["id"] for t in rubric["topics"]}) != 5:
        raise ValueError("Invalid policy topics")
    for topic in rubric["topics"]:
        criteria = topic["criteria"]
        if len({c["id"] for c in criteria}) != len(criteria) or sum(c["weight"] for c in criteria) != 100:
            raise ValueError("Objective IDs must be unique and weights must total 100")
        if any(type(c["weight"]) is not int or c["weight"] <= 0 or not c["target"] or not c["terms"] or c["target_kind"] not in ("implementation","study","study-or-implementation") for c in criteria):
            raise ValueError("Invalid objective")

def flatten(text):
    return re.sub(r"\s+", " ", text).strip()

class ValidationError(ValueError):
    """Safe, local error label; no untrusted model-generated text."""
    def __init__(self,reason,topic="",objective=""):
        self.reason=reason; self.topic=topic; self.objective=objective
        super().__init__(" / ".join(x for x in (reason,topic,objective) if x))

def document_passages(text, max_chars=600):
    """Provide the complete normalized source in ordered, addressable excerpts."""
    text=flatten(text)
    passages=[]; start=0
    while start<len(text):
        end=min(len(text),start+max_chars)
        if end<len(text):
            boundary=text.rfind(" ",start+max_chars//2,end+1)
            if boundary>start: end=boundary
        excerpt=text[start:end]
        passages.append({"id":f"P{len(passages)+1:04d}","text":excerpt})
        start=end
        while start<len(text) and text[start]==" ": start+=1
    return passages

def resolve_evidence(rows,passages):
    """Resolve model citations to verbatim source text, never generated quotations."""
    index={p["id"]:p["text"] for p in passages}
    for topic in rows:
        for objective in topic["objectives"]:
            ids=objective["evidence"]
            if not isinstance(ids,list) or len(ids)>3 or any(not isinstance(x,str) or x not in index for x in ids):
                raise ValidationError("Invalid evidence passage ID",topic["topic"],objective["id"])
            if objective["relevance"] and not ids:
                raise ValidationError("Missing evidence passage ID",topic["topic"],objective["id"])
            objective["evidence"]=[index[x] for x in dict.fromkeys(ids)]
    return rows

def response_schema(rubric, passages):
    """Require exactly one result for every rubric objective, without repeating IDs."""
    def obj(properties):
        return {"type":"object","properties":properties,"required":list(properties),"additionalProperties":False}
    ids=[p["id"] for p in passages]
    if not ids or len(ids)>900: raise ValidationError("Source passage count outside schema limits")
    objective=obj({
        "relevance":{"type":"integer","enum":[0,1,2,3,4]},
        "alignment":{"type":["integer","null"],"enum":[-4,-3,-2,-1,0,1,2,3,4,None]},
        "confidence":{"type":"integer","enum":[0,1,2,3,4]},
        "evidence":{"type":"array","items":{"type":"string","enum":ids},"maxItems":3},
        "rationale":{"type":"string"},
    })
    schema=obj({"scores":obj({t["id"]:obj({c["id"]:{"$ref":"#/$defs/objective"} for c in t["criteria"]}) for t in rubric["topics"]})})
    schema["$defs"]={"objective":objective}
    return schema

def unpack_response(payload,rubric):
    expected={t["id"]:{c["id"] for c in t["criteria"]} for t in rubric["topics"]}
    if not isinstance(payload,dict) or set(payload)!={"scores"} or not isinstance(payload.get("scores"),dict) or set(payload["scores"])!=set(expected):
        raise ValidationError("Missing or unexpected topics")
    result=[]
    for topic,criteria in expected.items():
        rows=payload["scores"][topic]
        if not isinstance(rows,dict) or set(rows)!=criteria:
            raise ValidationError("Missing or unexpected objectives",topic)
        output=[]
        for oid,item in rows.items():
            if not isinstance(item,dict) or set(item)!={"relevance","alignment","confidence","evidence","rationale"}:
                raise ValidationError("Unexpected objective structure",topic,oid)
            output.append({"id":oid,**item})
        result.append({"topic":topic,"objectives":output})
    return result

def validate_results(raw, rubric, text, basis):
    expected = {t["id"]: t for t in rubric["topics"]}
    if not isinstance(raw,list) or len(raw) != len(expected) or {x["topic"] for x in raw} != set(expected):
        raise ValidationError("Missing or duplicate topics")
    result=[]
    for topic in raw:
        definitions = {c["id"]: c for c in expected[topic["topic"]]["criteria"]}
        rows = topic["objectives"]
        if not isinstance(rows,list) or len(rows) != len(definitions) or {x["id"] for x in rows} != set(definitions):
            raise ValidationError("Missing or duplicate objectives",topic["topic"])
        reviewed=[]
        for row in rows:
            criterion=definitions[row["id"]]
            r,a,c=row["relevance"],row["alignment"],row["confidence"]
            evidence=row["evidence"]
            if type(r) is not int or not 0<=r<=4 or type(c) is not int or not 0<=c<=4:
                raise ValidationError("Invalid relevance or confidence",topic["topic"],row["id"])
            if a is not None and (type(a) is not int or not -4<=a<=4):
                raise ValidationError("Invalid alignment",topic["topic"],row["id"])
            if not isinstance(evidence,list) or len(evidence)>3 or any(not isinstance(q,str) or not q.strip() or len(q)>1000 for q in evidence) or (r and not evidence):
                raise ValidationError("Missing or malformed evidence",topic["topic"],row["id"])
            # The entire document has already been whitespace-normalized. Permit
            # only whitespace equivalence; every published quote still appears
            # literally in that exact normalized source. No fuzzy matching.
            evidence=[flatten(q) for q in evidence]
            if any(q not in text for q in evidence):
                raise ValidationError("Evidence not found in source",topic["topic"],row["id"])
            # Incidental mentions are not addressed. Ambiguous markup, missing base bill
            # context, or otherwise weak evidence must not become a directional score.
            if r<3 or c<2: a=None
            reviewed.append({"id":criterion["id"],"name":criterion["name"],"weight":criterion["weight"],
                "relevance":r,"alignment":None if a is None else a*25,"confidence":c*25 if r>=3 else None,
                "evidence":evidence,"rationale":str(row.get("rationale",""))[:700]})
        result.append(aggregate(topic["topic"],reviewed,basis))
    return result

def aggregate(topic,rows,basis):
    material=[x for x in rows if x["relevance"]>=3]
    coverage=sum(x["weight"] for x in material)
    comparable=bool(material) and all(x["alignment"] is not None for x in material)
    alignment=round(sum(x["weight"]*x["alignment"] for x in material)/coverage) if comparable else None
    confidence=min(x["confidence"] for x in material) if material else None
    values=[x["alignment"] for x in material if x["alignment"] is not None]
    direction=("Mixed" if any(v>0 for v in values) and any(v<0 for v in values) else
        "Unclear" if not comparable else "Advances" if alignment>0 else "Opposes" if alignment<0 else "Mixed") if material else ("Unclear" if any(x["relevance"] for x in rows) else "Not assessed")
    return {"topic":topic,"score":max((25*x["relevance"] for x in rows),default=0),
        "alignment":alignment,"coverage":coverage,"confidence":confidence,"direction":direction,
        "method":METHOD,"basis":basis,"objective_assessments":rows,
        "criteria_matches":[{"criterion":x["id"],"name":x["name"],"weight":x["weight"]} for x in material],
        "evidence":list(dict.fromkeys(q for x in material for q in x["evidence"]))[:6],
        "matched_terms":[],"caveat":"Alignment is conditional on the objectives materially addressed; coverage is independent of direction. Confidence is an ordinal evidence rating, not a probability. Proposed amendments are not assumed adopted."}


