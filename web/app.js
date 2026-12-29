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
function scoreFor(b){const t=$("topic").value;return t?b.scores.find(s=>s.topic===t)?.score||0:b.best_score}
function scoreInfo(b){return b.scores.find(s=>s.topic===($("topic").value||b.best_topic))||b.scores[0]}
function metric(name,value,detail){const c=el("div",undefined,"metric");return add(c,el("span",name,"label"),el("strong",number(value)),el("small",detail))}
function tag(text,cl){return el("span",text,"tag "+(cl||""))}
function small(text){return el("span",text,"subtext")}
function detailRow(label,text){return add(el("div",undefined,"detail-list"),el("span",label),el("span",text))}
function switchView(view){document.querySelectorAll(".view").forEach(x=>x.hidden=x.id!==view);document.querySelectorAll(".nav").forEach(x=>{x.classList.toggle("active",x.dataset.view===view);x.setAttribute("aria-selected",String(x.dataset.view===view))})}
let page=0;const perPage=40;let current=[];
function filter(){
  const q=$("query").value.trim().toLowerCase(),topic=$("topic").value,min=Number($("threshold").value);
  const cm=$("committee").value, sub=$("subcommittee").value,sponsor=$("sponsor").value,change=$("change").value,status=$("status").value,origin=$("origin").value;
  const squashed=q.replace(/\s+/g,"");
  current=data.bills.filter(b=>{
    const category=scoreFor(b), text=[b.id,b.title,b.summary.text,b.chief_patron,...b.sponsors.map(x=>x.name),...b.committees.map(x=>x.name),...b.subcommittee_assignments.map(x=>x.subcommittee),...b.dockets.map(x=>x.subcommittee),...b.amendments.map(x=>x.id)].join(" ").toLowerCase();
    return (!q||text.includes(q)||b.id.toLowerCase().includes(squashed))&&category>=min&&(!topic||category>0)&&(!cm||b.committees.some(c=>c.id===cm)||b.dockets.some(d=>d.committee_id===cm))&&(!sub||b.dockets.some(d=>d.committee_id+":"+d.subcommittee_id===sub)||b.subcommittee_assignments.some(a=>a.committee_id+":"+a.subcommittee_id===sub))&&(!sponsor||b.sponsors.some(x=>x.id===sponsor))&&(!change||b.change===change)&&(!status||b.status===status)&&(!origin||(origin==="carryover")===b.carryover);
  });
  const sort=$("sort").value;
  current.sort((a,b)=>sort==="score"?scoreFor(b)-scoreFor(a)||byText(a.id,b.id):sort==="introduced"?b.introduced.localeCompare(a.introduced):sort==="action"?b.latest_action.date.localeCompare(a.latest_action.date):byText(a.id,b.id));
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
    add(c1,btn,small(b.chief_patron||"Patron not available"),small(b.sponsors.length+" patron"+(b.sponsors.length===1?"":"s")),tag(b.status));
    add(c2,el("span",b.title),el("span",topicName($("topic").value||b.best_topic),"topic-label"));
    const info=scoreInfo(b),track=el("div",undefined,"track"),fill=el("span",undefined,"fill");fill.style.width=scoreFor(b)+"%";track.append(fill);
    add(c3,el("span",scoreFor(b),"score"),track,small(info.method.includes("Semantic")?"Semantic summary":"Provisional keyword"));if(b.conflict)c3.append(tag("Review potential conflict","conflict"));
    const names=dedupe(b.committees.map(x=>x.name));add(c4,el("span",names.join(" / ")||"No standing referral recorded"));
    const future=b.dockets.filter(x=>x.date>=new Date().toISOString().slice(0,10)).slice(0,2);
    if(future.length)for(const x of future)c4.append(small("Docket "+date(x.date)+" · "+(x.subcommittee||x.committee)));
    else if(b.subcommittee_assignments.length)c4.append(small("Last historical assignment: "+b.subcommittee_assignments.at(-1).subcommittee+" · "+date(b.subcommittee_assignments.at(-1).date)));
    else c4.append(small("No recorded subcommittee assignment"));
    add(c5,el("span",date(b.latest_action.date)),small(b.latest_action.description||"No action recorded"));
    add(c6,tag(b.change,b.change==="New bill"?"new":b.change.startsWith("Text")?"changed":""),small((b.versions.at(-1)?.id||"Version unavailable")+" · "+b.amendments.length+" amendment doc"+(b.amendments.length===1?"":"s")),link(b.url,"Official LIS record"));
    add(tr,c1,c2,c3,c4,c5,c6);body.append(tr);
  }
}
function openBill(b){
  $("detail-bill").textContent=b.id+" · "+b.status;$("detail-title").textContent=b.title;
  const p=$("detail-body");p.replaceChildren();
  const top=el("div",undefined,"detail-top");add(top,link(b.url,"Open official LIS bill"),tag(b.change),tag(b.summary.type),tag(b.conflict?"Potential conflict":"Review against exact text"));p.append(top);
  p.append(el("h3","Available summary"));p.append(el("p",b.summary.text||"A summary was not available; screening used the title only."));
  p.append(small("Summary document: "+(b.summary.document_id||"unavailable")+". Current reported text: "+(b.versions.at(-1)?.id||"unavailable")+". Summary and exact text version may differ."+(b.summary.ambiguous?" More than one summary at the highest stage was available.":"")));
  const grid=el("div",undefined,"detail-score-grid");p.append(el("h3","Policy screening"));p.append(grid);
  for(const s of [...b.scores].sort((a,b)=>b.score-a.score)){
    const c=el("article",undefined,"detail-score");add(c,el("span",s.score,"score"),el("h4",topicName(s.topic)),tag(s.direction),small(s.method+" · "+s.basis));
    if(s.matched_terms.length)c.append(el("p","Matched terms: "+s.matched_terms.join(", ")));
    if(s.ratings)c.append(el("p",Object.entries(s.ratings).map(([k,v])=>k+" "+v+"/4").join(" · ")));
    s.evidence.slice(0,4).forEach(x=>c.append(el("blockquote",x)));c.append(el("p",s.caveat));grid.append(c);
  }
  p.append(el("h3","Patrons and sponsors"));if(!b.sponsors.length)p.append(el("p","No patron records available."));for(const x of b.sponsors)p.append(detailRow(x.role,x.name));
  p.append(el("h3","Standing committee referrals"));if(!b.committees.length)p.append(el("p","None recorded in the bill feed."));for(const x of b.committees)p.append(detailRow(x.chamber,x.name+" — "+(x.last_action||"No action reported")+" ("+date(x.date)+")"));
  p.append(el("h3","Committee and subcommittee docket appearances"));if(!b.dockets.length)p.append(el("p","No docket appearance in the available feed. Inspect Data and methodology for feed availability."));for(const x of [...b.dockets].reverse())p.append(detailRow(date(x.date),x.committee+(x.subcommittee?" / "+x.subcommittee:"")+" — "+x.kind));
  p.append(el("h3","Historical subcommittee assignments"));if(!b.subcommittee_assignments.length)p.append(el("p","No assignment recorded in the history feed."));for(const x of [...b.subcommittee_assignments].reverse())p.append(detailRow(date(x.date),x.committee+" — "+x.subcommittee));
  p.append(el("h3","Text versions and amendments"));for(const x of [...b.versions].reverse())p.append(detailRow(date(x.date),x.id));for(const x of b.amendments)p.append(detailRow("Amendment ID",x.id));if(!b.versions.length&&!b.amendments.length)p.append(el("p","No text-version or amendment IDs reported."));p.append(small("Open official LIS bill to inspect the amendment or substitute text. The amendment feed currently supplies IDs, not full text."));
  p.append(el("h3","Legislative history"));if(!b.history.length)p.append(el("p","No history events available."));for(const x of [...b.history].reverse())p.append(detailRow(date(x.date),x.description+(x.reference?" · "+x.reference:"")));
  $("bill-dialog").showModal();
}
function renderCommittees(){
  const wrap=$("committee-cards");wrap.replaceChildren();
  for(const c of Object.values(data.committees).sort((a,b)=>byText(a.id,b.id))){
    const card=el("article",undefined,"committee-card"), related=data.bills.filter(b=>b.committees.some(x=>x.id===c.id)).length;
    add(card,el("h3",c.name),el("p",(c.chamber==="H"?"House":"Senate")+" · "+c.id+" · "+c.members.length+" roster members · "+related+" last recorded referrals"));
    const links=el("div",undefined,"links"),btn=el("button","View referred bills","mini-link");btn.onclick=()=>{$("committee").value=c.id;$("threshold").value="0";switchView("bills");filter()};links.append(btn);card.append(links);
    const members=el("details"),ul=el("ul");members.append(el("summary","Committee membership ("+c.members.length+")"));for(const m of c.members)ul.append(el("li",m.name));members.append(ul);card.append(members);
    for(const s of Object.values(data.subcommittees).filter(s=>s.committee_id===c.id)){
      const detail=el("details"),roster=el("ul"),sq=el("button","View docket / historical assignment matches","mini-link");sq.onclick=()=>{$("subcommittee").value=c.id+":"+s.id;$("committee").value="";$("threshold").value="0";switchView("bills");filter()};
      detail.append(el("summary",s.name+" ("+s.members.length+")"));detail.append(sq);for(const m of s.members)roster.append(el("li",m.name));detail.append(roster);card.append(detail);
    }
    wrap.append(card);
  }
}
function renderHealth(){
  const c=$("coverage");for(const [k,v] of Object.entries({ ...data.coverage, ...data.scoring})){if(typeof v==="object")continue;c.append(el("dt",k.replaceAll("_"," ")),el("dd",typeof v==="number"?number(v):String(v)))}
  for(const t of data.topics){const row=el("div");row.append(el("strong",t.name),el("p",t.description));$("rubric-list").append(row)}
  for(const x of data.feeds){const row=el("tr");row.append(el("td",x.feed),add(el("td"),tag(x.status,x.status==="ok"?"new":"changed")),el("td",x.rows===null?"—":number(x.rows)),add(el("td"),link(x.url,"Official feed")));$("feeds").append(row)}
}
function init(){
  if(!data||!Array.isArray(data.bills)){$("alert").hidden=false;$("alert").textContent="No successful data snapshot is available. Run the ingestion workflow.";return}
  $("session").textContent=data.session.slice(0,4)+" Regular Session";$("stamp").textContent="Data as of "+new Date(data.updated_at).toLocaleString();
  const high=data.bills.filter(b=>b.best_score>=70).length;const changed=data.bills.filter(b=>!["Baseline","Unchanged"].includes(b.change)).length;
  const amended=data.bills.filter(b=>b.amendments.length).length;
  $("summary").append(metric("Bills & resolutions",data.bills.length,data.coverage.carryovers+" LIS carryover flags"),metric("High relevance ≥70",high,"All five policy areas"),metric("Changed since last pull",changed,"New text or legislative activity"),metric("Bills with amendments",amended,data.coverage.amendment_ids+" amendment IDs"),metric("Subcommittees",data.coverage.subcommittee_records,data.coverage.committee_records+" standing committees"));
  const warnings=data.feeds.filter(x=>x.status!=="ok").map(x=>x.feed+" "+x.status);if((Date.now()-Date.parse(data.updated_at))>48*3600*1000)warnings.unshift("Snapshot older than 48 hours");if(warnings.length){$("alert").hidden=false;$("alert").textContent=warnings.join(" · ")+"; check official LIS for current status."}
  data.topics.forEach(t=>option($("topic"),t.id,t.name));Object.values(data.committees).sort((a,b)=>byText(a.name,b.name)).forEach(c=>option($("committee"),c.id,(c.chamber==="H"?"House":"Senate")+" — "+c.name));Object.entries(data.subcommittees).sort(([,a],[,b])=>byText(a.name,b.name)).forEach(([k,s])=>option($("subcommittee"),k,(data.committees[s.committee_id]?.name||s.committee_id)+" — "+s.name));
  const members=new Map();data.bills.forEach(b=>b.sponsors.forEach(s=>members.set(s.id,s.name)));[...members].sort((a,b)=>byText(a[1],b[1])).forEach(([k,v])=>option($("sponsor"),k,v));
  dedupe(data.bills.map(b=>b.status)).sort(byText).forEach(x=>option($("status"),x,x));
  ["query","topic","threshold","committee","subcommittee","sponsor","change","status","origin","sort"].forEach(id=>$(id).addEventListener(id==="query"?"input":"change",filter));
  $("reset").onclick=()=>{["query","topic","committee","subcommittee","sponsor","change","status","origin"].forEach(x=>$(x).value="");$("threshold").value="0";$("sort").value="score";filter()};
  $("prev").onclick=()=>{page--;renderRows()};$("next").onclick=()=>{page++;renderRows()};
  document.querySelectorAll(".nav").forEach(x=>x.onclick=()=>switchView(x.dataset.view));$("close-dialog").onclick=()=>$("bill-dialog").close();
  renderCommittees();renderHealth();filter();
  if(!data.changes.length)$("empty-changes").hidden=false;
  for(const x of [...data.changes].reverse()){
    const b=data.bills.find(b=>b.id===x.bill),billCell=el("td");if(b){const btn=el("button",b.id,"bill-button");btn.onclick=()=>openBill(b);billCell.append(btn)}else billCell.textContent=x.bill;
    $("change-rows").append(add(el("tr"),el("td",x.at),billCell,el("td",x.event),el("td",(x.previous_version||"—")+" / "+(x.current_version||"—")),el("td",(x.new_amendments||[]).join(", ")||"—")));
  }
}
init();
