"""Separate independent policy rollback watchlist; not an organizational position.

Specific mechanism screens are leads, not determinations. Confirmed entries are
explicitly reviewed, scoped to the bill/session/version/date; changes require review.
"""
import re

VERSION = "2026-12-29.1"
CONFIRMED = {
    ("20271", "SB852"): {
        "version": "SB852", "date": "2026-11-09",
        "reason": "Suspends Virginia's RGGI participation and repeals its statutory framework.",
        "source": "https://legiscan.com/VA/text/SB852/2027",
    },
}
# Title/summary and full-text patterns must express an action, not merely a topic.
# Full-text matches can be existing law, removed language or a proposed amendment.
# All automated leads remain Review required.
RULES = [
    ("RGGI withdrawal / suspension", re.compile(
        r"\b(?:withdraw\w*|suspend\w*|terminat\w*|end\w*|prohibit\w*)\b[^.;]{0,150}\b(?:regional greenhouse gas initiative|RGGI)\b"
        r"|\b(?:regional greenhouse gas initiative|RGGI)\b[^.;]{0,75}\b(?:withdrawal|suspension|repeal)\b"
        r"|\b(?:Virginia Clean Energy (?:and|&) Community Flood Preparedness Act)\s*[;,:]\s*repeal\b", re.I)),
    ("Renewable portfolio standard rollback", re.compile(
        r"\brepeal\w*\b[^.;]{0,170}\brenewable (?:energy )?portfolio standard\b"
        r"|\brenewable (?:energy )?portfolio standard(?: program(?: requirements)?)?\s*[;,:]\s*repeal\b"
        r"|\b(?:repeal\w*|eliminat\w*)\s+(?:§+\s*)?56-585\.5\b", re.I)),
    ("Clean energy mandate repeal", re.compile(
        r"\b(?:repeal\w*|eliminat\w*)\b[^.;]{0,100}\b(?:Virginia Clean Economy Act|clean electricity standard|zero-carbon electricity (?:standard|requirement)s?|greenhouse gas emissions (?:standard|limit)s?)\b"
        r"|\b(?:Virginia Clean Economy Act|clean electricity standard|greenhouse gas emissions standard)s?\s*[;,:]\s*repeal\b", re.I)),
]

def scan(text, basis, document, source):
    # Exclude marked deletions; flatten whitespace to match clauses spanning lines.
    flat = re.sub(r"\s+", " ", re.sub(r"\[DELETED:.*?\]", " ", text, flags=re.S)).strip()
    found = []
    for reason, pattern in RULES:
        m = pattern.search(flat)
        if m:
            found.append({"reason":reason,"basis":basis,"document":document,
                          "source":source,"evidence":m.group(0)})
    return found

def summary_findings(b):
    v = b["versions"][-1]["id"] if b["versions"] else ""
    # Sentence-level summary candidates; preserve source and title distinction.
    return (scan(b["title"],"LIS title",v,b["url"])
            + scan(b["summary"]["text"],"LIS summary",b["summary"].get("document_id",""),b["url"]))

def preliminary(b):
    return bool((b["session"], b["id"]) in CONFIRMED or summary_findings(b))

def assess(b, previous, documents):
    """Returns separate findings for current bill and amendment documents."""
    key = (b["session"], b["id"])
    reviewed = CONFIRMED.get(key)
    current = b["versions"][-1] if b["versions"] else {}
    exact = bool(reviewed and current.get("id") == reviewed["version"]
                 and current.get("date") == reviewed["date"])
    findings = summary_findings(b)
    prior = previous.get("opposition",{})
    f = b.get("full_text",{})
    v = f.get("id","")
    text = documents.get((b["id"],v))
    # Remember only same-fingerprint full-text results, not previously inferred positions.
    full_key = f.get("content_hash") if f.get("status") == "Verified current text" else None
    if full_key:
        if text:
            findings += scan(text,"Verified full-text candidate",v,f.get("official_url",b["url"]))
            screened = True
        elif prior.get("screen_version") == VERSION and prior.get("full_key") == full_key:
            findings += [x for x in prior.get("findings",[]) if x["basis"]=="Verified full-text candidate"]
            screened = prior.get("full_screened",False)
        else:
            screened = False
    else:
        screened = False
    amendments = []
    for a in b.get("amendment_reviews",[]):
        ah = a.get("content_hash")
        if a.get("status") != "Verified amendment text" or not ah:
            continue
        at = documents.get((b["id"],a["id"]))
        if at:
            hits = scan(at,"Proposed amendment candidate",a["id"],a.get("url",b["url"]))
            amendments.append({"id":a["id"],"content_hash":ah,"findings":hits})
        elif prior.get("screen_version") == VERSION:
            old = next((x for x in prior.get("amendments",[]) if x["id"]==a["id"] and x["content_hash"]==ah),None)
            if old:
                amendments.append(old)
        for s in a.get("scores",[]):
            if s.get("method")=="Semantic full-text assessment" and s["score"]>=55 and any(x.get("alignment") is not None and x["alignment"]<0 and x["relevance"]>=3 for x in s.get("objective_assessments",[])):
                findings.append({"reason":"Potential conflict with a tracked policy: "+s["topic"],
                                 "basis":"Semantic proposed amendment assessment","document":a["id"],
                                 "source":a.get("url",b["url"]),"evidence":"; ".join(s.get("evidence",[])[:1])})
    for s in b["scores"]:
        if s.get("method")=="Semantic full-text assessment" and s["score"]>=55 and any(x.get("alignment") is not None and x["alignment"]<0 and x["relevance"]>=3 for x in s.get("objective_assessments",[])):
            findings.append({"reason":"Potential conflict with a tracked policy: "+s["topic"],
                             "basis":"Semantic current bill assessment","document":v,
                             "source":f.get("official_url",b["url"]),"evidence":"; ".join(s.get("evidence",[])[:1])})
    findings += [x for a in amendments for x in a["findings"]]
    if reviewed:
        findings.insert(0,{"reason":reviewed["reason"] if exact else "Previously reviewed bill: new text version requires re-review.",
                           "basis":"Independent review" if exact else "Prior independent review (not current)",
                           "document":reviewed["version"],"source":reviewed["source"],"evidence":""})
    status = "Confirmed opposition" if exact else "Review required" if findings else "Not flagged"
    return {"status":status,"findings":findings,"screen_version":VERSION,
            "full_key":full_key,"full_screened":screened,"amendments":amendments}
