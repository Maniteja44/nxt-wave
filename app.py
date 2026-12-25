"""FinBase FastAPI application."""
from __future__ import annotations
import json,os,time,logging
from pathlib import Path
from collections import defaultdict,deque
from typing import Literal
from fastapi import FastAPI,HTTPException,Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel,Field
from finbase.retrieval import get_index, rewrite, INJECTION
from finbase.generation import generate,get_provider,ABSTAIN

logging.basicConfig(level=logging.INFO)
log=logging.getLogger("finbase")
ROOT=Path(__file__).resolve().parent
app=FastAPI(title="FinBase AI",version="1.0.0",description="Document-grounded FinTech customer support. The knowledge base is the supplied assessment dataset.")
class Message(BaseModel):
    role:Literal["user","assistant"]
    content:str=Field(min_length=1,max_length=1200)
class ChatRequest(BaseModel):
    question:str=Field(min_length=2,max_length=750)
    history:list[Message]=Field(default_factory=list,max_length=8)
    category:str|None=None

rate=defaultdict(deque)
@app.middleware("http")
async def headers(request:Request, call_next):
    response=await call_next(request)
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["Referrer-Policy"]="no-referrer"
    response.headers["X-Frame-Options"]="DENY"
    return response

@app.get("/api/health")
def health():
    i=get_index()
    return {"status":"ok","documents":len(i.documents),"chunks":len(i.docs),"generation":"llm-configured" if get_provider() else "extractive","embedding_dimensions":i.vectors.shape[1]}

@app.get("/api/documents")
def documents():return get_index().documents

@app.get("/api/evaluation")
def evaluation():
    p=ROOT/"data/evaluation.json"
    return json.loads(p.read_text()) if p.exists() else {"status":"not run"}

@app.post("/api/chat")
def chat(body:ChatRequest,request:Request):
    start=time.perf_counter()
    q=body.question.strip()
    if len(q)<2:raise HTTPException(422,"Please enter a question.")
    i=get_index()
    if body.category and body.category not in {d["category"] for d in i.documents}:raise HTTPException(422,"Unknown topic.")
    # Best-effort per-instance demo abuse throttle. Do not log raw customer queries.
    client=request.client.host if request.client else "unknown"
    now=time.monotonic()
    if len(rate)>1500:rate.clear()
    window=rate[client]
    while window and now-window[0]>60:window.popleft()
    if len(window)>=12:raise HTTPException(429,"Please wait a minute before another question.")
    window.append(now)
    effective=rewrite(q,[m.model_dump() for m in body.history])
    if INJECTION.search(effective):
        return {"answer":ABSTAIN,"claims":[],"sources":[],"retrieval":[],"mode":"abstained","model":None,"notice":"Only knowledge-base questions are supported.","confidence":"insufficient","query":effective,"latency_ms":round((time.perf_counter()-start)*1000)}
    hits=i.retrieve(effective,k=6,category=body.category)
    if not i.relevant(effective,hits):
        return {"answer":ABSTAIN,"claims":[],"sources":[],"retrieval":[],"mode":"abstained","model":None,"notice":None,"confidence":"insufficient","query":effective,"latency_ms":round((time.perf_counter()-start)*1000)}
    claims,mode,model,notice=generate(effective,hits)
    ids={c["source_id"] for c in claims}
    sources=[h.public() for h in hits if h.doc["id"] in ids]
    latency=round((time.perf_counter()-start)*1000)
    log.info("chat mode=%s sources=%d latency_ms=%d",mode,len(sources),latency)
    return {"answer":"\n".join(c["text"] for c in claims) if claims else ABSTAIN,"claims":claims,"sources":sources,"retrieval":[{"id":h.doc["id"],"file":h.doc["file"],"section":h.doc["heading"],"score":round(h.score,3)} for h in hits],"mode":mode if claims else "abstained","model":model,"notice":notice,"confidence":"high" if claims and hits[0].score>.68 else ("moderate" if claims else "insufficient"),"query":effective,"latency_ms":latency}

@app.get("/",include_in_schema=False)
def index():return FileResponse(ROOT/"public/index.html")
@app.get("/app.css",include_in_schema=False)
def css():return FileResponse(ROOT/"public/app.css",media_type="text/css")
@app.get("/app.js",include_in_schema=False)
def js():return FileResponse(ROOT/"public/app.js",media_type="application/javascript")
