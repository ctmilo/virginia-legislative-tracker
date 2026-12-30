"""Licensed full-text adapter. LIS stays authoritative for official document IDs.
LegiScan Public API data (CC BY 4.0); https://legiscan.com/legiscan.
Only derived evidence and metadata are published; document cache is not deployed.
"""
from __future__ import annotations
import base64, hashlib, html, json, os, re, subprocess, tempfile, time
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlencode, urlsplit, unquote
from urllib.request import Request, urlopen

class BudgetExceeded(Exception): pass

class TextHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True); self.parts=[]; self.ignore=0
    def handle_starttag(self,tag,attrs):
        if tag in ("script","style","head"): self.ignore+=1
        if tag in ("p","div","br","li","tr","section","h1","h2","h3","h4"): self.parts.append("\n")
        # Preserve explicit strike/delete and insertion distinctions in HTML.
        if tag in ("del","s","strike"): self.parts.append(" [DELETED: ")
        if tag=="ins": self.parts.append(" [INSERTED: ")
    def handle_endtag(self,tag):
        if tag in ("script","style","head"): self.ignore=max(0,self.ignore-1)
        if tag in ("p","div","li","tr","section","h1","h2","h3","h4"): self.parts.append("\n")
        if tag in ("del","s","strike","ins"): self.parts.append("] ")
    def handle_data(self,data):
        if not self.ignore: self.parts.append(data)

def extract_document(doc):
    raw=base64.b64decode(doc["doc"],validate=True)
    if len(raw)>25_000_000: raise ValueError("Document exceeds extraction limit")
    mime=doc.get("mime","").lower()
    if raw.startswith(b"%PDF") or "pdf" in mime:
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"bill.pdf";p.write_bytes(raw)
            result=subprocess.run(["pdftotext","-layout",str(p),"-"],capture_output=True,timeout=45,check=True)
            text=result.stdout.decode("utf-8",errors="replace")
    elif "html" in mime or raw.lstrip().startswith(b"<"):
        parser=TextHTML()
        parser.feed(raw.decode("utf-8-sig",errors="replace"))
        text="".join(parser.parts)
    elif mime.startswith("text/"): text=raw.decode("utf-8-sig",errors="replace")
    else: raise ValueError("Unsupported document MIME")
    text="\n".join(re.sub(r"[^\S\n]+"," ",line).strip() for line in text.splitlines() if line.strip())
    if len(text)<75: raise ValueError("Empty or non-extractable document")
    return text

def safe_url(value):
    if not isinstance(value,str): return ""
    p=urlsplit(value)
    return value if p.scheme=="https" and p.hostname in ("lis.virginia.gov","legiscan.com","lis.blob.core.windows.net") else ""

def source_matches(entry, bill, version):
    """Require exact official LIS bill + document identifiers, never guess by date."""
    s=urlsplit(entry.get("state_link",""))
    path=unquote(s.path).rstrip("/").upper()
    allowed={str(bill["session"])}
    if bill.get("carryover"): allowed.add(str(int(bill["session"][:4])-1)+bill["session"][-1])
    return s.hostname=="lis.virginia.gov" and any(
        path==f"/BILL-DETAILS/{session}/{bill['id']}/TEXT/{version}".upper() or
        path==f"/BILL-DETAILS/{session}/{bill['id']}/AMENDMENT/{version}".upper() or
        path==f"/BILL-DETAILS/{session}/{bill['id']}/AMENDMENTS/{version}".upper()
        for session in allowed)

def bill_number(value):
    m=re.fullmatch(r"([A-Z]+)\s*0*(\d+)",str(value).upper().strip())
    return m[1]+str(int(m[2])) if m else ""

class Client:
    def __init__(self,key,cache,limit):
        self.key=key; self.root=Path(cache); self.root.mkdir(parents=True,exist_ok=True); self.limit=limit; self.calls=0
    def call(self,op,**params):
        if self.calls>=self.limit: raise BudgetExceeded()
        self.calls+=1
        # Honor published API intervals; no concurrent flood.
        try:
            req=Request("https://api.legiscan.com/?"+urlencode({"key":self.key,"op":op,**params}),headers={"User-Agent":"VA independent legislative tracker (daily, cached)"})
            with urlopen(req,timeout=45) as res: result=json.load(res)
            if result.get("status")!="OK": raise ValueError("LegiScan returned non-OK status")
            return result
        except Exception as e:
            # Do not log the URL/API key, nor an exception which may contain it.
            raise RuntimeError("LegiScan "+op+" request failed: "+type(e).__name__) from None
        finally: time.sleep(.18)
    def cached(self,key,producer):
        filename=self.root/(hashlib.sha256(key.encode()).hexdigest()+".json")
        if filename.exists():
            try: return json.loads(filename.read_text())
            except (OSError,ValueError): pass
        value=producer()
        tmp=filename.with_suffix(".tmp");tmp.write_text(json.dumps(value,ensure_ascii=False));tmp.replace(filename)
        return value

def get_document(client,entry,kind,bill):
    key="doc_id" if kind=="bill" else "amendment_id"
    ident=entry[key]
    hash_key=entry.get("text_hash" if kind=="bill" else "amendment_hash","")
    def fetch():
        r=client.call("getBillText" if kind=="bill" else "getAmendment",id=ident)
        d=r["text" if kind=="bill" else "amendment"]
        if str(d.get(key))!=str(ident): raise ValueError("wrong returned document")
        # Some provider amendment records omit bill_id; verify when available.
        if d.get("bill_id") and str(d["bill_id"])!=str(bill): raise ValueError("wrong returned bill")
        text=extract_document(d)
        return {"text":text,"content_hash":hashlib.sha256(text.encode()).hexdigest()}
    return client.cached(f"document:{kind}:{ident}:{hash_key}",fetch)

def empty_record(b):
    v=b["versions"][-1]["id"] if b["versions"] else ""
    return {"status":"Not retrieved","id":v,"source":"LegiScan (CC BY 4.0)","url":"","official_url":b["url"]+("/text/"+v if v else ""),"documents":[],"amendment_documents":[]}

def enrich(bills,session,prior,key,cache,limit,semantic_enabled=False):
    """Return transient texts keyed by (bill id, LIS document id); published metadata only."""
    import semantic
    old={b["id"]:b for b in prior.get("bills",[])}
    monthly=prior.get("text_ingestion",{}); month=time.strftime("%Y-%m",time.gmtime())
    used=monthly.get("month_calls",0) if monthly.get("month")==month else 0
    client=Client(key,cache,min(limit,max(0,9000-used))) if key and limit and used<9000 else None
    documents={}; errors=0; index={}; status="No API key configured" if not key else "API budget exhausted or disabled"
    for b in bills:
        b["full_text"]=empty_record(b)
        prev=old.get(b["id"],{})
        previous_ams={a["id"]:a for a in prev.get("amendment_reviews",[])}
        b["amendment_reviews"]=[previous_ams.get(a["id"],{"id":a["id"],"status":"Not retrieved","url":b["url"]+"/text/"+a["id"],"source":"LIS ID"}) for a in b["amendments"]]
        # Preserve previously verified same-version derived reviews when API unavailable or queued.
        if prev.get("version_hash")==b["version_hash"] and prev.get("full_text",{}).get("status")=="Verified current text":
            b["full_text"]=dict(prev["full_text"])
            b["amendment_reviews"]=prev.get("amendment_reviews",b["amendment_reviews"])
    if client:
        try:
            yr=int(session[:4])
            sessions=client.call("getSessionList",state="VA")["sessions"]
            target=[s for s in sessions if int(s["year_start"])==yr and int(s["year_end"])==yr and not int(s.get("special",0))]
            if len(target)!=1: raise ValueError("No unique Virginia regular session")
            master=client.call("getMasterListRaw",id=target[0]["session_id"])["masterlist"]
            index={bill_number(x.get("number")):x for x in master.values() if isinstance(x,dict) and x.get("bill_id")}
            status="Connected"
        except Exception as e:
            errors+=1;status="Provider index unavailable — retry next run: "+type(e).__name__
    # Favor new noncarryovers, high preliminary relevance, and records with amendments; all eventually queued.
    def priority(b):
        p=old.get(b["id"],{})
        return (not b.get("opposition_priority",False),not (b["full_text"]["status"]=="Verified current text" and p.get("score_key")!=b.get("score_key")),b["full_text"]["status"]=="Verified current text",b.get("carryover",False),-b.get("preliminary_score",p.get("best_score",0)),b["id"])
    for b in sorted(bills,key=priority):
        if not client or not index: continue
        identifier=b["id"]; entry=index.get(identifier); v=b["full_text"]["id"]; prev=old.get(identifier,{})
        if not entry or not v:
            if b["full_text"]["status"]!="Verified current text": b["full_text"]["status"]="No matching provider bill/version"
            continue
        # A previously scored version is not re-requested when the provider index and LIS version agree.
        previous_verified=b["full_text"]["status"]=="Verified current text"
        same_provider=previous_verified and b["full_text"].get("change_hash")==entry.get("change_hash")
        pending_semantic=semantic_enabled and (semantic.pending(prev.get("scores",[]),b.get("opposition_priority",False),b.get("status","")) or any(semantic.pending(a.get("scores",[]),b.get("opposition_priority",False),b.get("status","")) for a in prev.get("amendment_reviews",[])))
        if same_provider and prev.get("opposition",{}).get("screen_version")==b.get("opposition_screen_version") and prev.get("opposition",{}).get("full_screened",False) and all(any(o["id"]==a["id"] and o["content_hash"]==a.get("content_hash") for o in prev.get("opposition",{}).get("amendments",[])) for a in prev.get("amendment_reviews",[]) if a.get("status")=="Verified amendment text") and b["full_text"].get("amendment_complete") and prev.get("score_key")==b.get("score_key") and all("full-text" in x["method"].lower() for x in prev.get("scores",[])) and not pending_semantic: continue
        try:
            p=client.cached(f"bill:{entry['bill_id']}:{entry.get('change_hash','')}",lambda:client.call("getBill",id=entry["bill_id"])["bill"])
            if bill_number(p.get("bill_number"))!=identifier or str(p.get("bill_id"))!=str(entry["bill_id"]): raise ValueError("Provider bill mismatch")
            matched=[x for x in p.get("texts",[]) if source_matches(x,b,v)]
            if len(matched)!=1:
                b["full_text"]["status"]="Exact official version not matched"
            else:
                x=matched[0]; r=get_document(client,x,"bill",entry["bill_id"])
                documents[(identifier,v)]=r["text"]
                b["full_text"].update(status="Verified current text",url=safe_url(x.get("url")),official_url=safe_url(x.get("state_link")),content_hash=r["content_hash"],change_hash=entry.get("change_hash"),documents=[{"provider_id":x["doc_id"],"id":v,"date":x.get("date"),"type":x.get("type"),"url":safe_url(x.get("url"))}])
            # Separate proposed amendments; do not fold them into current text or assume adoption.
            ams=[]; existing={a["id"]:a for a in b.get("amendment_reviews",[])}
            for a in b["amendments"]:
                aid=a["id"]; match=[x for x in p.get("amendments",[]) if source_matches(x,b,aid)]
                review={"id":aid,"status":"Exact amendment not matched","url":b["url"]+"/text/"+aid,"source":"LIS ID"}
                if len(match)==1:
                    x=match[0]
                    try:
                        r=get_document(client,x,"amendment",entry["bill_id"])
                        documents[(identifier,aid)]=r["text"]
                        review.update(status="Verified amendment text",url=safe_url(x.get("state_link")),provider_url=safe_url(x.get("url")),content_hash=r["content_hash"],adopted=x.get("adopted"),provider_id=x["amendment_id"],source="LegiScan (CC BY 4.0)")
                        if existing.get(aid,{}).get("content_hash")==r["content_hash"]: review["scores"]=existing[aid].get("scores",[])
                    except BudgetExceeded:
                        review=existing.get(aid,review)
                    except Exception:
                        errors+=1;review=existing.get(aid,review)
                elif aid in existing: review=existing[aid]
                ams.append(review)
            b["amendment_reviews"]=ams
            b["full_text"]["amendment_complete"]=all(a["status"]=="Verified amendment text" for a in ams)
        except BudgetExceeded:
            if not previous_verified: b["full_text"]["status"]="Queued — daily API cap"
            continue
        except Exception:
            errors+=1
            if not previous_verified: b["full_text"]["status"]="Provider or extraction error"
    return documents,{"status":status,"calls":client.calls if client else 0,"errors":errors,"month":month,"month_calls":used+(client.calls if client else 0),"daily_cap":limit,"source":"LegiScan API CC BY 4.0","source_url":"https://legiscan.com/legiscan","verified_bills":sum(b["full_text"]["status"]=="Verified current text" for b in bills),"verified_amendments":sum(a["status"]=="Verified amendment text" for b in bills for a in b["amendment_reviews"])}
