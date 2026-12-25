"use strict";
const $ = id => document.getElementById(id);
const shell=document.querySelector(".shell");
const categories=[
 ["Fixed deposits & wealth","₹","What is the senior citizen FD rate for one year?"],
 ["Payments & UPI","⇄","When will my failed UPI payment be reversed?"],
 ["Credit cards","▣","What is the annual fee for the Luxe credit card?"],
 ["Savings accounts","▤","What is the minimum savings account balance?"],
 ["Personal loans","◈","What are the personal loan foreclosure charges?"],
 ["KYC & security","◇","What documents are accepted for KYC?"]
];
const examples=[categories[1],categories[4],categories[0],categories[5]];
let history=[],currentCategory=null,busy=false,conversationVersion=0;
function el(tag,cls,text){const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n}
function button(cls,text,fn){const b=el("button",cls,text);b.type="button";b.addEventListener("click",fn);return b}
async function json(url,options){const r=await fetch(url,options);if(!r.ok){let d;try{d=await r.json()}catch{}throw Error(typeof d?.detail==="string"?d.detail:"Request failed. Please try again.")}return r.json()}
function renderTopics(){
 $("topics").replaceChildren(...categories.map(([name,symbol,q])=>{const b=button("topic"+(name===currentCategory?" selected":""),"",()=>{setTopic(currentCategory===name?null:name);showView("chat");$("question").focus()});b.append(el("span","",symbol),el("div","",name));return b}));
}
function setTopic(category){currentCategory=category;renderTopics();$("topicBadge").hidden=!category;$("topicBadge").replaceChildren();if(category){$("topicBadge").append(el("span","",category),button("","×",()=>setTopic(null)))}}
function renderExamples(){$("examples").replaceChildren(...examples.map(([name,symbol,q])=>{const b=button("example","",()=>ask(q));const top=el("div","ex-top");top.append(el("span","symbol",symbol),el("span","","↗"));b.append(top,el("strong","",q),el("small","",name));return b}))}
function showView(view){["chat","documents","evaluation"].forEach(v=>$(v+"View").hidden=v!==view);document.querySelectorAll(".nav-link").forEach(b=>b.classList.toggle("active",b.dataset.view===view));$("pageTitle").textContent=({chat:"Assistant",documents:"Knowledge base",evaluation:"Evaluation"})[view];shell.classList.remove("show-nav");if(view==="documents")loadDocs();if(view==="evaluation")loadEval()}
function scrollBottom(){$("chatScroll").scrollTop=$("chatScroll").scrollHeight}
function resetChat(){conversationVersion++;history=[];busy=false;$("sendBtn").disabled=false;$("messages").replaceChildren();$("welcome").hidden=false;setTopic(null);$("question").value="";renderSource([]);showView("chat");$("question").focus()}
function appendUser(text){const row=el("div","message user");row.append(el("div","bubble",text));$("messages").append(row);scrollBottom()}
function loading(){const row=el("div","message assistant"),bubble=el("div","bubble"),dots=el("div","loading");dots.append(el("i"),el("i"),el("i"));bubble.append(el("div","message-name","FinBase AI"),dots);row.append(el("div","avatar","F"),bubble);$("messages").append(row);scrollBottom();return row}
function openSources(){shell.classList.remove("hide-sources");shell.classList.add("show-sources")}
function renderSource(sources,claims=[],selected){const holder=$("sourceDetail");holder.replaceChildren();if(!sources.length){const empty=el("div","empty-source");empty.append(el("div","empty-icon","▤"),el("h3","","Trace every answer"),el("p","","Ask a policy question to see its supporting references."));holder.append(empty);return}
 sources.forEach((s,i)=>{const card=el("article","source-card"+(selected===s.id?" active":""));card.dataset.source=s.id;card.append(el("span","source-num","SOURCE "+(i+1)),el("h3","",s.heading),el("div","source-meta",s.title+" · "+s.file+" · "+(s.location? s.location+" ":"page ")+s.page+(s.page_end&&s.page_end!==s.page?"–"+s.page_end:"")+" · "+s.code));if(s.subheading)card.append(el("div","source-meta",s.subheading));claims.filter(c=>c.source_id===s.id).forEach(c=>card.append(el("blockquote","",c.quote)));const details=el("details");details.append(el("summary","","View retrieved passage"),el("p","full-text",s.text));card.append(details,el("div","source-meta","Retrieval score: "+s.score.toFixed(2)+" · cosine: "+s.similarity.toFixed(2)));holder.append(card)});if(selected){const card=[...holder.children].find(c=>c.dataset.source===selected);if(card)card.scrollIntoView({block:"nearest"})}}
function assistant(data){const row=el("div","message assistant"),bubble=el("div","bubble"),head=el("div","message-name","FinBase AI");head.append(el("span","mode"+(data.mode==="extractive"?" offline":""),data.mode==="llm"?"Grounded LLM":data.mode==="extractive"?"Verbatim evidence":data.mode==="abstained"?"Not found":"Support"));bubble.append(head);if(data.claims?.length){data.claims.forEach(c=>{const p=el("p","claim",c.text);const i=data.sources.findIndex(s=>s.id===c.source_id);if(i>=0)p.append(button("cite",String(i+1),()=>{openSources();renderSource(data.sources,data.claims,c.source_id)}));bubble.append(p)})}else bubble.append(el("p","claim",data.answer));if(data.notice)bubble.append(el("div","notice",data.notice));const meta=el("div","claim-meta");if(data.sources?.length)meta.append(button("meta-action",data.sources.length+" source"+(data.sources.length>1?"s":"")+" ↗",()=>{openSources();renderSource(data.sources,data.claims)}));meta.append(el("span","",data.latency_ms+" ms"),el("span","","Evidence: "+data.confidence));if(data.model)meta.append(el("span","",data.model));meta.append(button("meta-action","Copy",async()=>{try{await navigator.clipboard.writeText(data.answer)}catch{}}));bubble.append(meta);row.append(el("div","avatar","F"),bubble);$("messages").append(row);renderSource(data.sources||[],data.claims||[]);scrollBottom()}
async function ask(text){text=text.trim();if(busy||text.length<2)return;showView("chat");busy=true;const version=conversationVersion;$("sendBtn").disabled=true;$("welcome").hidden=true;$("question").value="";$("question").style.height="auto";appendUser(text);const pending=loading();const recent=history.slice(-8).map(m=>({...m,content:m.content.slice(0,1200)}));try{const data=await streamed({method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({question:text,history:recent,category:currentCategory})},pending);if(version!==conversationVersion)return;pending.remove();assistant(data);history.push({role:"user",content:text},{role:"assistant",content:data.answer})}catch(e){if(version!==conversationVersion)return;pending.remove();assistant({answer:e.message,claims:[],sources:[],mode:"error",confidence:"unavailable",latency_ms:0})}finally{if(version===conversationVersion){busy=false;$("sendBtn").disabled=false;$("question").focus()}}}
const percent=n=>Number.isFinite(n)?Math.round(n*100)+"%":"—";
function stat(name,value){const b=el("div","stat");b.append(el("span","",name),el("strong","",value));return b}
async function loadDocs(){try{const ds=await json("/api/documents");$("docStats").replaceChildren(stat("Policy documents",ds.length),stat("Pages",ds.reduce((a,x)=>a+x.pages,0)),stat("Indexed chunks",ds.reduce((a,x)=>a+x.chunks,0)));$("docList").replaceChildren(...ds.map(d=>{const r=el("article","doc-row"),info=el("div");info.append(el("h3","",d.title),el("small","",d.file+" · "+d.code+" · "+(d.pages?d.pages+" pages":d.file.split(".").pop().toUpperCase())));r.append(el("div","symbol","▤"),info,el("span","doc-count",d.chunks+" chunks"));return r}))}catch(e){$("docList").textContent=e.message}}
async function loadEval(){try{const d=await json("/api/evaluation");$("evalStats").replaceChildren(stat("Test questions",d.cases||0),stat("Recall@5",percent(d.retrieval?.hybrid?.recall_at_5)),stat("Citation evidence",percent(d.citation_accuracy)));const wrap=$("evalTable");wrap.replaceChildren();const card=el("article","eval-card");card.append(el("h3","","Retrieval comparison"));Object.entries(d.retrieval||{}).forEach(([method,m])=>{const r=el("div","metric-row"),bar=el("div","bar"),fill=el("i");fill.style.width=percent(m.recall_at_5);bar.append(fill);r.append(el("span","",method.toUpperCase()),bar,el("strong","",percent(m.recall_at_5)),el("span","","MRR "+m.mrr_at_5.toFixed(2)));card.append(r)});wrap.append(card);const metrics=el("article","eval-card");metrics.append(el("h3","","Evidence & answer checks"),el("p","source-meta",d.mode),el("div","stat-grid"));metrics.lastChild.append(stat("Answer correctness",percent(d.answer_correctness)),stat("Abstention",percent(d.abstention_accuracy)),stat("Citation evidence",percent(d.citation_accuracy)));metrics.append(el("p","source-meta",d.groundedness_proxy));wrap.append(metrics);const cases=el("div","eval-card");cases.append(el("h3","","Evaluation cases"));(d.details||[]).forEach(c=>{const r=el("div","eval-case");r.append(el("span",c.answer_correct?"result-good":"result-bad",c.answer_correct?"PASS":"FAIL"),el("span","",c.question));cases.append(r)});wrap.append(cases)}catch(e){$("evalTable").textContent=e.message}}
$("chatForm").addEventListener("submit",e=>{e.preventDefault();ask($("question").value)});$("question").addEventListener("keydown",e=>{if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();ask($("question").value)}});$("question").addEventListener("input",e=>{e.target.style.height="auto";e.target.style.height=Math.min(120,e.target.scrollHeight)+"px"});$("newChat").addEventListener("click",resetChat);$("menuBtn").addEventListener("click",()=>shell.classList.toggle("show-nav"));$("sourcesBtn").addEventListener("click",openSources);$("closeSources").addEventListener("click",()=>{shell.classList.remove("show-sources");shell.classList.add("hide-sources")});document.querySelectorAll(".nav-link").forEach(b=>b.addEventListener("click",()=>showView(b.dataset.view)));
renderTopics();renderExamples();json("/api/health").then(d=>{$("sideStatus").textContent=d.chunks+" chunks · "+d.documents+" documents";$("liveStatus").textContent=d.generation==="llm-configured"?"LLM connected":"Evidence mode"}).catch(()=>{$("liveStatus").textContent="Offline";$("sideStatus").textContent="Check the backend"});

async function streamed(options,pending,onClaim){
 const response=await fetch("/api/chat/stream",options);
 if(!response.ok)throw Error(response.status===429?"Please wait a minute and retry.":"Chat request failed ("+response.status+")");
 const reader=response.body.pipeThrough(new TextDecoderStream()).getReader();
 let buffer="",first=true,result;
 while(true){
  const {done,value}=await reader.read();
  if(done)break;
  buffer+=value;
  const lines=buffer.split("\n");buffer=lines.pop();
  for(const line of lines){
   if(!line.trim())continue;
   const event=JSON.parse(line);
   if(event.event==="retrieved"&&pending)pending.querySelector(".message-name").textContent="Checking "+event.count+" passages…";
   if(event.event==="claim"){
    onClaim?.(event.claim);
    if(pending){
     const bubble=pending.querySelector(".bubble");
     if(first)bubble.replaceChildren(el("div","message-name","FinBase AI · Checking citations…"));
     first=false;bubble.append(el("p","claim",event.claim.text));scrollBottom();
    }
   }
   if(event.event==="final")result=event.data;
  }
 }
 if(!result)throw Error("Response interrupted. Please retry.");
 return result;
}

const normalizeFact=s=>s.toLowerCase().replace(/(\d),(?=\d)/g,"$1").replace(/(\d+)\.0+(?=%)/g,"$1").replace(/[-–\s]+/g," ").trim();
function scoreLive(c,d,events){
 const cites=d.claims.length>0&&d.claims.every(a=>d.sources.some(s=>s.id===a.source_id&&s.file===c.file&&normalizeFact(s.text).includes(normalizeFact(a.quote))));
 const facts=c.expected.every(x=>normalizeFact(d.answer).includes(normalizeFact(x)));
 const pass=c.file?d.mode==="llm"&&cites&&facts:d.mode==="abstained"&&!d.claims.length;
 return {...c,pass:!!pass,mode:d.mode,model:d.model,latency:d.latency_ms,events,cites,facts,answer:d.answer,claims:d.claims,notice:d.notice,sources:d.sources.map(({id,file,page,heading})=>({id,file,page,heading}))};
}
let liveRows=[],running=false;
function renderChecks(){
 const expanded=new Set([...$("liveResults").children].flatMap((node,i)=>node.open?[i]:[]));
 const rows=liveRows,generated=rows.filter(r=>r.mode==="llm");
 $("runStatus").textContent=rows.length+"/42 checked · "+generated.length+" LLM · "+rows.filter(r=>r.mode==="extractive").length+" fallback · "+rows.filter(r=>r.mode==="abstained").length+" abstained · "+rows.filter(r=>r.pass).length+" passed · "+generated.filter(r=>r.cites).length+" cited · "+generated.filter(r=>r.events).length+" streamed";
 $("liveResults").replaceChildren(...rows.map((r,i)=>{
  const item=el("details",""),summary=el("summary",r.pass?"result-good":"result-bad",(i+1)+". "+r.mode+" · "+(r.pass?"PASS":"REVIEW")+" · "+r.question);
  item.open=expanded.has(i);
  item.append(summary,el("p","",r.answer),el("p","source-meta",[r.split,r.model,r.notice,"Expected: "+(r.expected.join(", ")||"abstain"),"Claim events: "+r.events].filter(Boolean).join(" · ")));
  for(const a of r.claims||[]){
   const source=r.sources?.find(s=>s.id===a.source_id);
   item.append(el("blockquote","",(source?source.file+" · "+source.heading+" · p. "+source.page:a.source_id)+" · "+a.quote));
  }
  return item;
 }));
 $("exportLive").hidden=!rows.length;
}
$("exportLive").onclick=()=>{
 const link=el("a");link.href=URL.createObjectURL(new Blob([JSON.stringify(liveRows,null,2)],{type:"application/json"}));
 link.download="finbase-live.json";link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000);
};
$("runLive").onclick=async()=>{
 if(running){running=false;$("runLive").disabled=true;return}
 running=true;const btn=$("runLive");btn.textContent="Stop after current check";
 try{
  const cases=await json("/api/evaluation/cases");
  if(liveRows.length===cases.length)liveRows=[];
  renderChecks();
  for(const c of cases.slice(liveRows.length)){
   if(!running)break;
   const start=Date.now();let events=0;
   try{
    const d=await streamed({method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({question:c.question}),signal:AbortSignal.timeout(45000)},null,()=>events++);
    liveRows.push(scoreLive(c,d,events));
   }catch(err){liveRows.push({...c,mode:"error",answer:err.message,pass:false,events})}
   renderChecks();
   try{sessionStorage.setItem("finbase-run-v1",JSON.stringify(liveRows))}catch{}
   if(running&&liveRows.length<cases.length)await new Promise(resolve=>setTimeout(resolve,Math.max(0,6400-(Date.now()-start))));
  }
 }catch(err){$("runStatus").textContent=err.message}
 finally{running=false;btn.disabled=false;btn.textContent=liveRows.length&&liveRows.length<42?"Resume live checks":"Run 42 live checks"}
};
try{liveRows=JSON.parse(sessionStorage.getItem("finbase-run-v1")||"[]");if(liveRows.length){renderChecks();if(liveRows.length<42)$("runLive").textContent="Resume live checks"}}catch{liveRows=[]}
