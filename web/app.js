/* No HTML is constructed from LIS text; use textContent for source fields. */
"use strict";
const data=window.LEGISLATIVE_DATA;
const $=id=>document.getElementById(id);
const el=(tag,text,cl)=>{const x=document.createElement(tag);if(text!==undefined)x.textContent=String(text);if(cl)x.className=cl;return x};
const add=(p,...xs)=>{xs.forEach(x=>p.append(x));return p};
const link=(url,text)=>{const a=el("a",text);a.href=url;a.target="_blank";a.rel="noopener";return a};
const number=n=>Number(n||0).toLocaleString();
const date=s=>s?String(s).slice(0,10):"—";
const dedupe=xs=>[...new Set(xs.filter(Boolean))];
const byText=(a,b)=>a.localeCompare(b,undefined,{numeric:true});
const topicName=id=>data.topics.find(t=>t.id===id)?.name||"No strong category";
function option(select,value,label){const o=el("option",label);o.value=value;select.append(o)}
const OPPOSITION="opposition";
const watchlist=()=> $("topic").value===OPPOSITION;
const flagged=b=>["Confirmed opposition","Review required"].includes(b.opposition?.status);
const oppositionRank=b=>b.opposition?.status==="Confirmed opposition"?2:flagged(b)?1:0;
const oppositionReasons=b=>dedupe((b.opposition?.findings||[]).map(x=>x.reason));
function relevantScores(b){const t=watchlist()?"":$("topic").value;return [...b.scores.map(s=>({...s,document:"Current bill"})),...(b.amendment_reviews||[]).flatMap(a=>(a.scores||[]).map(s=>({...s,document:"Amendment "+a.id})))].filter(s=>!t||s.topic===t)}
function scoreInfo(b){return relevantScores(b).sort((a,b)=>b.score-a.score||Number(b.alignment!=null)-Number(a.alignment!=null)||((b.coverage??-1)-(a.coverage??-1)))[0]||b.scores[0]}
function scoreFor(b){return scoreInfo(b)?.score||0}
function alignmentFor(b){return scoreInfo(b)?.alignment??-101}
function coverageFor(b){return scoreInfo(b)?.coverage??-1}
function alignmentLabel(s){return s.alignment==null?"Alignment not assessed":"Alignment "+(s.alignment>0?"+":"")+s.alignment+"/100 · "+s.direction}
function coverageLabel(s){return s.coverage==null?"Coverage not assessed":"Topic coverage "+s.coverage+"%"}
function candidateLabel(s){return s.candidate_weight>0?"Objective leads: "+s.candidate_weight+"% of topic weight (unverified)":""}
function reviewMetrics(s){const wrap=el("div",undefined,"review-metrics");add(wrap,small(alignmentLabel(s)),small(coverageLabel(s)));if(s.confidence!=null)wrap.append(small("Evidence confidence "+s.confidence+"/100"));if(candidateLabel(s))wrap.append(small(candidateLabel(s)));return wrap}
function objectiveDetails(s){
  const wrap=el("div",undefined,"objective-details"), defs=data.topics.find(t=>t.id===s.topic)?.criteria||[];
  const rows=s.objective_assessments?.filter(x=>x.relevance>0)||s.criteria_matches||[];
  if(!rows.length)return wrap;
  wrap.append(el("h4",s.objective_assessments?"Individual objectives":"Candidate objective matches"));
  for(const x of rows){
    const d=defs.find(y=>y.id===(x.id||x.criterion));const detail=el("details",undefined,"objective-detail");
    detail.append(el("summary",x.name+" · "+(x.weight??d?.weight??0)+"% weight"+(x.relevance!=null?" · relevance "+x.relevance*25:"")));
    if(d?.target)detail.append(el("p",d.target));
    if(x.relevance!=null){detail.append(small(x.relevance<3?"Not materially addressed":x.alignment==null?"Direction not assessed":"Alignment "+(x.alignment>0?"+":"")+x.alignment+"/100"));if(x.confidence!=null)detail.append(small("Evidence confidence "+x.confidence+"/100"));if(x.rationale)detail.append(el("p",x.rationale));}
    else detail.append(small("Unverified lead · "+x.strength+" · "+x.term));
    for(const q of (Array.isArray(x.evidence)?x.evidence:x.evidence?[x.evidence]:[]))detail.append(el("blockquote",q));wrap.append(detail)
  }
  if(s.objective_assessments){const omitted=s.objective_assessments.filter(x=>x.relevance===0);if(omitted.length)wrap.append(small("Not addressed: "+omitted.map(x=>x.name).join("; ")))}
  return wrap
}
function methodLabel(s){return s.method==="Semantic full-text assessment"?"Semantic full text":s.method.includes("Full-text")?"Full-text mechanism screen":"Summary fallback"}
function updatePolicyTabs(){
  const t=$("topic").value;
  document.querySelectorAll(".policy-tab").forEach(x=>{x.classList.toggle("active",x.dataset.topic===t);x.setAttribute("aria-pressed",String(x.dataset.topic===t))});
  $("opposition-filter-label").hidden=!watchlist();
  $("threshold").disabled=watchlist();
  $("direction").disabled=watchlist();
  $("score-heading").textContent=watchlist()?"Opposition assessment":"Relevance / alignment / coverage";
  $("sort").querySelector('option[value="score"]').textContent=watchlist()?"Confirmed opposition first":"Highest relevance";
  $("policy-description").textContent=watchlist()?"Confirmed opposition is an independent, version-specific research classification. Review required flags possible policy rollback or conflict, including proposed amendments—not an adopted position. Counts exclude failed bills. Relevance threshold and direction filters do not apply here.":data.topics.find(x=>x.id===t)?.description||"All five policy areas. A bill can appear in more than one tab. Tab counts show non-failed records with relevance ≥55; proposed amendments are included independently.";
}
function initPolicyTabs(){
  const wrap=$("policy-tabs");
  for(const t of [{id:"",tab:"All policy areas"},...data.topics,{id:OPPOSITION,tab:"Opposition watchlist"}]){
    const scoreCount=data.bills.filter(b=>b.status!=="Failed"&&(t.id===OPPOSITION?flagged(b):[...b.scores,...(b.amendment_reviews||[]).flatMap(a=>a.scores||[])].some(s=>(!t.id||s.topic===t.id)&&s.score>=55))).length;
    const btn=el("button",undefined,"policy-tab");btn.type="button";btn.dataset.topic=t.id;if(t.id===OPPOSITION)btn.classList.add("opposition-tab");
    add(btn,el("span",t.tab||t.name),el("small",String(scoreCount)));
    btn.setAttribute("title",scoreCount+(t.id===OPPOSITION?" non-failed opposition watchlist records":" non-failed records with relevance at least 55"));
    btn.onclick=()=>{$("topic").value=t.id;if(t.id===OPPOSITION)history.replaceState(null,"","#opposition");else if(location.hash==="#opposition")history.replaceState(null,"",location.pathname+location.search);filter()};wrap.append(btn);
  }
  updatePolicyTabs()
}
function metric(name,value,detail){const c=el("div",undefined,"metric");return add(c,el("span",name,"label"),el("strong",number(value)),el("small",detail))}
function tag(text,cl){return el("span",text,"tag "+(cl||""))}
function oppositionBadge(b){return tag(b.opposition.status,b.opposition.status==="Confirmed opposition"?"conflict":"changed")}
function originLabel(b){return b.carryover?"LIS carryover":b.introduced&&b.introduced.slice(0,4)<b.session.slice(0,4)?"Prefiled for "+b.session.slice(0,4):"No carryover flag"}
function small(text){return el("span",text,"subtext")}
function detailRow(label,text){return add(el("div",undefined,"detail-list"),el("span",label),el("span",text))}
function switchView(view){document.querySelectorAll(".view").forEach(x=>x.hidden=x.id!==view);document.querySelectorAll(".nav").forEach(x=>{x.classList.toggle("active",x.dataset.view===view);x.setAttribute("aria-selected",String(x.dataset.view===view))})}
let page=0;const perPage=40;let current=[];
function filter(){
  const q=$("query").value.trim().toLowerCase(),topic=$("topic").value,min=Number($("threshold").value);
  const cm=$("committee").value, sub=$("subcommittee").value,sponsor=$("sponsor").value,change=$("change").value,status=$("status").value,origin=$("origin").value;
  const squashed=q.replace(/\s+/g,""), review=$("text-status").value, direction=$("direction").value, oppositionFilter=$("opposition-filter").value;
  updatePolicyTabs();
  if(!watchlist()&&location.hash==="#opposition")history.replaceState(null,"",location.pathname+location.search);
  current=data.bills.filter(b=>{
    const category=scoreFor(b), text=[b.id,b.title,b.summary.text,b.chief_patron,...b.sponsors.map(x=>x.name),...b.committees.map(x=>x.name),...b.subcommittee_assignments.map(x=>x.subcommittee),...b.dockets.map(x=>x.subcommittee),...b.amendments.map(x=>x.id)].join(" ").toLowerCase();
    const reviewOK=!review||(review==="verified"&&(b.full_text?.status==="Verified current text"))||(review==="semantic"&&relevantScores(b).some(s=>s.method==="Semantic full-text assessment"))||(review==="pending"&&b.full_text?.status!=="Verified current text")||(review==="amendments"&&(b.amendment_reviews||[]).some(a=>a.status==="Verified amendment text"));
    const policyOK=watchlist()?flagged(b)&&(!oppositionFilter||b.opposition.status===oppositionFilter):(!direction||relevantScores(b).some(s=>s.direction===direction&&s.score>=min))&&category>=min&&(!topic||category>0);
    return reviewOK&&policyOK&&(!q||text.includes(q)||b.id.toLowerCase().includes(squashed))&&(!cm||b.committees.some(c=>c.id===cm)||b.dockets.some(d=>d.committee_id===cm))&&(!sub||b.dockets.some(d=>d.committee_id+":"+d.subcommittee_id===sub)||b.subcommittee_assignments.some(a=>a.committee_id+":"+a.subcommittee_id===sub))&&(!sponsor||b.sponsors.some(x=>x.id===sponsor))&&(!change||b.change===change)&&(!status||(status==="not-failed"?b.status!=="Failed":b.status===status))&&(!origin||(origin==="carryover")===b.carryover);
  });
  const sort=$("sort").value;
  current.sort((a,b)=>sort==="score"&&watchlist()?oppositionRank(b)-oppositionRank(a)||byText(a.id,b.id):sort==="score"?scoreFor(b)-scoreFor(a)||byText(a.id,b.id):sort==="align"?alignmentFor(b)-alignmentFor(a)||scoreFor(b)-scoreFor(a)||byText(a.id,b.id):sort==="coverage"?coverageFor(b)-coverageFor(a)||scoreFor(b)-scoreFor(a)||byText(a.id,b.id):sort==="introduced"?b.introduced.localeCompare(a.introduced):sort==="action"?b.latest_action.date.localeCompare(a.latest_action.date):byText(a.id,b.id));
  page=0;renderRows();
}
function renderRows(){
  const body=$("bill-rows");body.replaceChildren();
  const pages=Math.max(1,Math.ceil(current.length/perPage));page=Math.min(page,pages-1);
  $("result-count").textContent=number(current.length)+" of "+number(data.bills.length)+" records";
  $("page-status").textContent="Page "+(page+1)+" of "+pages;$("prev").disabled=page===0;$("next").disabled=page>=pages-1;
  if(!current.length){const row=el("tr"),td=el("td","No bills match the filters.","empty");td.colSpan=6;body.append(add(row,td));return}
  for(const b of current.slice(page*perPage,(page+1)*perPage)){
    const tr=el("tr"), c1=el("td",undefined,"bill"), c2=el("td",undefined,"title"), c3=el("td",undefined,"relevance"),c4=el("td",undefined,"committee-cell"),c5=el("td",undefined,"action-cell"),c6=el("td",undefined,"change-cell");
    const btn=el("button",b.id,"bill-button");btn.type="button";btn.addEventListener("click",()=>openBill(b));
    add(c1,btn,small(b.chief_patron||"Patron not available"),small(b.sponsors.length+" patron"+(b.sponsors.length===1?"":"s")),tag(b.status),small(originLabel(b)));
    add(c2,el("span",b.title),el("span",topicName(watchlist()?scoreInfo(b).topic:$("topic").value||scoreInfo(b).topic),"topic-label"));
    if(flagged(b)&&!watchlist())c2.append(oppositionBadge(b));
    const info=scoreInfo(b),track=el("div",undefined,"track"),fill=el("span",undefined,"fill");fill.style.width=scoreFor(b)+"%";track.append(fill);
    if(watchlist()){
      c3.append(oppositionBadge(b));for(const reason of oppositionReasons(b).slice(0,3))c3.append(small(reason));
      if(b.opposition.findings.some(x=>x.basis.toLowerCase().includes("amendment")))c3.append(small("Includes proposed amendment lead"));
    }else{
      add(c3,el("span",scoreFor(b),"score"),track,small(methodLabel(info)),small(info.document||"Current bill"),reviewMetrics(info));if(info.direction==="Opposes"||info.direction==="Mixed")c3.append(tag("Review potential conflict","conflict"));
    }
    const names=dedupe(b.committees.map(x=>x.name));add(c4,el("span",names.join(" / ")||"No standing referral recorded"));
    const future=b.dockets.filter(x=>x.date>=new Date().toISOString().slice(0,10)).slice(0,2);
    if(future.length)for(const x of future)c4.append(small("Docket "+date(x.date)+" · "+(x.subcommittee||x.committee)));
    else if(b.subcommittee_assignments.length)c4.append(small("Last historical assignment: "+b.subcommittee_assignments.at(-1).subcommittee+" · "+date(b.subcommittee_assignments.at(-1).date)));
    else c4.append(small("No recorded subcommittee assignment"));
    add(c5,el("span",date(b.latest_action.date)),small(b.latest_action.description||"No action recorded"));
    add(c6,tag(b.change,b.change==="New bill"?"new":b.change.startsWith("Text")?"changed":""),small((b.versions.at(-1)?.id||"Version unavailable")+" · "+b.amendments.length+" amendment doc"+(b.amendments.length===1?"":"s")),small(b.full_text?.status||"Awaiting full text"),link(b.url,"Official LIS record"));
    add(tr,c1,c2,c3,c4,c5,c6);body.append(tr);
  }
}
function openBill(b){
  $("detail-bill").textContent=b.id+" · "+b.status;$("detail-title").textContent=b.title;
  const p=$("detail-body");p.replaceChildren();
  const top=el("div",undefined,"detail-top");add(top,link(b.url,"Open official LIS bill"),tag(b.change),tag(b.summary.type),tag(b.conflict?"Potential conflict":"Review against exact text"));p.append(top);
  p.append(detailRow("Session origin",originLabel(b)+" · "+date(b.introduced)));
  if(flagged(b)){
    p.append(el("h3","Opposition watchlist"));
    const box=el("article",undefined,"panel");box.append(oppositionBadge(b));
    for(const x of b.opposition.findings){
      box.append(el("h4",x.reason),small(x.basis+" · "+x.document));if(x.evidence)box.append(el("blockquote",x.evidence));if(x.source)box.append(link(x.source,"Source document"));
    }
    box.append(small("Independent research classification, not CCL approval. Automated leads require substantive review; proposed amendments are not assumed adopted."));
    p.append(box);
  }
  p.append(el("h3","Current reported bill text"));
  const f=b.full_text||{};p.append(tag(f.status||"Not retrieved",f.status==="Verified current text"?"new":"changed"));
  if(f.official_url)p.append(link(f.official_url,"Read exact LIS version "+(f.id||""))); if(f.url)p.append(link(f.url," · Provider text"));
  if(f.content_hash)p.append(small("Verified document fingerprint: "+f.content_hash.slice(0,16)+"…"));
  if(f.score_status)p.append(small(f.score_status));
  p.append(el("h3","Available summary (reference only when full text reviewed)"));p.append(el("p",b.summary.text||"A summary was not available; screening used the title only."));
  p.append(small("Summary document: "+(b.summary.document_id||"unavailable")+". Current reported text: "+(b.versions.at(-1)?.id||"unavailable")+". Summary and exact text version may differ."+(b.summary.ambiguous?" More than one summary at the highest stage was available.":"")));
  const grid=el("div",undefined,"detail-score-grid");p.append(el("h3","Policy screening"));p.append(grid);
  for(const s of [...b.scores].sort((a,b)=>b.score-a.score)){
    const c=el("article",undefined,"detail-score");add(c,el("span",s.score,"score"),el("h4",topicName(s.topic)),tag(s.direction),small(s.method+" · "+s.basis),reviewMetrics(s));
    c.append(objectiveDetails(s));
    if(s.matched_terms.length)c.append(el("p","Matched terms: "+s.matched_terms.join(", ")));
    if(s.ratings)c.append(el("p",Object.entries(s.ratings).map(([k,v])=>k+" "+v+"/4").join(" · ")));
    s.evidence.slice(0,4).forEach(x=>c.append(el("blockquote",x)));c.append(el("p",s.caveat));grid.append(c);
  }
  p.append(el("h3","Patrons and sponsors"));if(!b.sponsors.length)p.append(el("p","No patron records available."));for(const x of b.sponsors)p.append(detailRow(x.role,x.name));
  p.append(el("h3","Standing committee referrals"));if(!b.committees.length)p.append(el("p","None recorded in the bill feed."));for(const x of b.committees)p.append(detailRow(x.chamber,x.name+" — "+(x.last_action||"No action reported")+" ("+date(x.date)+")"));
  p.append(el("h3","Committee and subcommittee docket appearances"));if(!b.dockets.length)p.append(el("p","No docket appearance in the available feed. Inspect Data and methodology for feed availability."));for(const x of [...b.dockets].reverse())p.append(detailRow(date(x.date),x.committee+(x.subcommittee?" / "+x.subcommittee:"")+" — "+x.kind));
  p.append(el("h3","Historical subcommittee assignments"));if(!b.subcommittee_assignments.length)p.append(el("p","No assignment recorded in the history feed."));for(const x of [...b.subcommittee_assignments].reverse())p.append(detailRow(date(x.date),x.committee+" — "+x.subcommittee));
  p.append(el("h3","Text versions and amendments"));for(const x of [...b.versions].reverse())p.append(detailRow(date(x.date),x.id));for(const x of b.amendments)p.append(detailRow("Amendment ID",x.id));if(!b.versions.length&&!b.amendments.length)p.append(el("p","No text-version or amendment IDs reported."));p.append(small("Separate amendment review: these scores are not applied to the bill unless incorporated in a verified later bill version. Adopted status is provided by the text provider where available."));
  for(const a of b.amendment_reviews||[]){
    const card=el("article",undefined,"panel");add(card,el("h4",a.id),tag(a.status,a.status==="Verified amendment text"?"new":"changed"));
    if(a.url)card.append(link(a.url,"Official source"));if(a.provider_url)card.append(link(a.provider_url," · Provider copy"));
    if(a.adopted!==undefined&&a.adopted!==null)card.append(small("Provider adopted flag: "+(Number(a.adopted)===1?"Yes":"No / not reported as adopted")));
    for(const s of [...(a.scores||[])].sort((x,y)=>y.score-x.score).filter(s=>s.score>0)){
      add(card,el("h4",topicName(s.topic)+" · relevance "+s.score),small(methodLabel(s)),reviewMetrics(s));
      card.append(objectiveDetails(s));
      for(const e of s.evidence.slice(0,3))card.append(el("blockquote",e));card.append(small(s.caveat));
    }
    p.append(card);
  }
  p.append(el("h3","Legislative history"));if(!b.history.length)p.append(el("p","No history events available."));for(const x of [...b.history].reverse())p.append(detailRow(date(x.date),x.description+(x.reference?" · "+x.reference:"")));
  $("bill-dialog").showModal();
}
function renderCommittees(){
  const wrap=$("committee-cards");wrap.replaceChildren();
  for(const c of Object.values(data.committees).sort((a,b)=>byText(a.id,b.id))){
    const card=el("article",undefined,"committee-card"), related=data.bills.filter(b=>b.committees.some(x=>x.id===c.id)).length;
    add(card,el("h3",c.name),el("p",(c.chamber==="H"?"House":"Senate")+" · "+c.id+" · "+c.members.length+" roster members · "+related+" last recorded referrals"));
    const links=el("div",undefined,"links"),btn=el("button","View referred bills","mini-link");btn.onclick=()=>{$("committee").value=c.id;$("topic").value="";$("threshold").value="0";switchView("bills");filter()};links.append(btn);card.append(links);
    const members=el("details"),ul=el("ul");members.append(el("summary","Committee membership ("+c.members.length+")"));for(const m of c.members)ul.append(el("li",m.name));members.append(ul);card.append(members);
    for(const s of Object.values(data.subcommittees).filter(s=>s.committee_id===c.id)){
      const detail=el("details"),roster=el("ul"),sq=el("button","View docket / historical assignment matches","mini-link");sq.onclick=()=>{$("subcommittee").value=c.id+":"+s.id;$("committee").value="";$("topic").value="";$("threshold").value="0";switchView("bills");filter()};
      detail.append(el("summary",s.name+" ("+s.members.length+")"));detail.append(sq);for(const m of s.members)roster.append(el("li",m.name));detail.append(roster);card.append(detail);
    }
    wrap.append(card);
  }
}
function renderHealth(){
  const c=$("coverage");for(const [k,v] of Object.entries({ ...data.coverage, ...data.scoring, ...data.text_ingestion})){if(typeof v==="object")continue;c.append(el("dt",k.replaceAll("_"," ")),el("dd",typeof v==="number"?number(v):String(v)))}
  for(const t of data.topics){
    const row=el("article",undefined,"panel");row.append(el("h3",t.name),el("p",t.description));
    const table=el("table",undefined,"objective-table"), head=add(el("thead"),add(el("tr"),el("th","Objective"),el("th","Weight"),el("th","Target")));table.append(head);
    const body=el("tbody");for(const x of t.criteria||[])body.append(add(el("tr"),el("td",x.name),el("td",(x.weight??"—")+"%"),el("td",x.target||"")));table.append(body);row.append(table);$("rubric-list").append(row)
  }
  for(const x of data.feeds){const row=el("tr");row.append(el("td",x.feed),add(el("td"),tag(x.status,x.status==="ok"?"new":"changed")),el("td",x.rows===null?"—":number(x.rows)),add(el("td"),link(x.url,"Official feed")));$("feeds").append(row)}
}
function init(){
  if(!data||!Array.isArray(data.bills)){$("alert").hidden=false;$("alert").textContent="No successful data snapshot is available. Run the ingestion workflow.";return}
  $("session").textContent=data.session.slice(0,4)+" Regular Session";$("stamp").textContent="Data as of "+new Date(data.updated_at).toLocaleString();
  const ai=data.scoring||{};
  if(ai.semantic_status){$("ai-status").hidden=false;const n=ai.semantic_assessed||0,m=ai.semantic_amendments||0;$("ai-status").textContent="AI review: "+ai.semantic_status+" · "+number(n)+" bills, "+number(m)+" amendments substantively assessed · "+number(ai.semantic_day_calls)+"/"+number(ai.semantic_daily_cap)+" requests today";}
  const high=data.bills.filter(b=>Math.max(b.best_score,b.amendment_best_score||0)>=70).length;const changed=data.bills.filter(b=>!["Baseline","Unchanged"].includes(b.change)).length;
  const amended=data.bills.filter(b=>b.amendments.length).length;
  $("summary").append(metric("Bills & resolutions",data.bills.length,data.coverage.carryovers+" LIS carryover flags"),metric("High relevance ≥70",high,"All five policy areas"),metric("Changed since last pull",changed,"New text or legislative activity"),metric("Bills with amendments",amended,data.coverage.amendment_ids+" amendment IDs"),metric("Full text verified",data.text_ingestion?.verified_bills||0,(data.text_ingestion?.verified_amendments||0)+" verified amendments"));
  const warnings=data.feeds.filter(x=>x.status!=="ok").map(x=>x.feed+" "+x.status);if((Date.now()-Date.parse(data.updated_at))>48*3600*1000)warnings.unshift("Snapshot older than 48 hours");if(warnings.length){$("alert").hidden=false;$("alert").textContent=warnings.join(" · ")+"; check official LIS for current status."}
  data.topics.forEach(t=>option($("topic"),t.id,t.name));option($("topic"),OPPOSITION,"Opposition watchlist");initPolicyTabs();Object.values(data.committees).sort((a,b)=>byText(a.name,b.name)).forEach(c=>option($("committee"),c.id,(c.chamber==="H"?"House":"Senate")+" — "+c.name));Object.entries(data.subcommittees).sort(([,a],[,b])=>byText(a.name,b.name)).forEach(([k,s])=>option($("subcommittee"),k,(data.committees[s.committee_id]?.name||s.committee_id)+" — "+s.name));
  const members=new Map();data.bills.forEach(b=>b.sponsors.forEach(s=>members.set(s.id,s.name)));[...members].sort((a,b)=>byText(a[1],b[1])).forEach(([k,v])=>option($("sponsor"),k,v));
  dedupe(data.bills.map(b=>b.status)).sort(byText).forEach(x=>option($("status"),x,x));
  ["query","topic","threshold","committee","subcommittee","sponsor","change","status","origin","sort","text-status","direction","opposition-filter"].forEach(id=>$(id).addEventListener(id==="query"?"input":"change",filter));
  $("reset").onclick=()=>{["query","topic","committee","subcommittee","sponsor","change","status","origin","text-status","direction","opposition-filter"].forEach(x=>$(x).value="");$("threshold").value="0";$("sort").value="score";filter()};
  $("prev").onclick=()=>{page--;renderRows()};$("next").onclick=()=>{page++;renderRows()};
  document.querySelectorAll(".nav").forEach(x=>x.onclick=()=>switchView(x.dataset.view));$("close-dialog").onclick=()=>$("bill-dialog").close();
  if(location.hash==="#opposition")$("topic").value=OPPOSITION;if(location.hash==="#objectives")switchView("objectives");
  renderCommittees();renderHealth();filter();
  if(!data.changes.length)$("empty-changes").hidden=false;
  for(const x of [...data.changes].reverse()){
    const b=data.bills.find(b=>b.id===x.bill),billCell=el("td");if(b){const btn=el("button",b.id,"bill-button");btn.onclick=()=>openBill(b);billCell.append(btn)}else billCell.textContent=x.bill;
    $("change-rows").append(add(el("tr"),el("td",x.at),billCell,el("td",x.event),el("td",(x.previous_version||"—")+" / "+(x.current_version||"—")),el("td",(x.new_amendments||[]).join(", ")||"—")));
  }
}
init();
