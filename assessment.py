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

def validate_results(raw, rubric, text, basis):
    expected = {t["id"]: t for t in rubric["topics"]}
    if not isinstance(raw,list) or len(raw) != len(expected) or {x["topic"] for x in raw} != set(expected):
        raise ValueError("Missing/duplicate topics")
    result=[]
    for topic in raw:
        definitions = {c["id"]: c for c in expected[topic["topic"]]["criteria"]}
        rows = topic["objectives"]
        if not isinstance(rows,list) or len(rows) != len(definitions) or {x["id"] for x in rows} != set(definitions):
            raise ValueError("Missing/duplicate objectives")
        reviewed=[]
        for row in rows:
            criterion=definitions[row["id"]]
            r,a,c=row["relevance"],row["alignment"],row["confidence"]
            evidence=row["evidence"]
            if type(r) is not int or not 0<=r<=4 or type(c) is not int or not 0<=c<=4:
                raise ValueError("Invalid relevance/confidence")
            if a is not None and (type(a) is not int or not -4<=a<=4):
                raise ValueError("Invalid alignment")
            if not isinstance(evidence,list) or len(evidence)>3 or any(not isinstance(q,str) or not q or len(q)>1000 or q not in text for q in evidence) or (r and not evidence):
                raise ValueError("Unsupported evidence")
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
