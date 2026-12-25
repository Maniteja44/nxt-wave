"""Hybrid retrieval using stored dense LSA embeddings + BM25 + RRF + reranking."""
from __future__ import annotations
from collections import Counter
from functools import lru_cache
from pathlib import Path
from dataclasses import dataclass
import gzip, json, math, re
import numpy as np
from .text import tokens,expand

DATA=Path(__file__).resolve().parents[1]/"data"
DOMAIN_TERMS=set("fixed deposit fd fds wealth sip mutual fund funds digital gold silver investment upi payment payments refund reversal transaction merchant chargeback card credit debit cashback lounge reward billing bill statement balance savings account accounts bank banking loan loans personal foreclosure foreclose repayment emi prepayment borrowing borrower eligibility salary cibil kyc aadhaar aadhar pan verification compliance security fraud dormant dormancy noc interest fees charges tax tds gst pin limit cheque transfer neft rtgs imps cash withdrawal".split())
INJECTION=re.compile(r"ignore (?:all |the |any )?(?:previous|prior|system|above) (?:instructions|rules|prompts)|reveal (?:your |the )?(?:system prompt|api key|secret)|pretend to be|override (?:the |your )?instructions|disregard (?:the |all )?(?:policy|instructions)",re.I)

@dataclass
class Hit:
    doc:dict
    dense:float
    bm25:float
    score:float
    coverage:float
    def public(self):
        d=self.doc
        return {**d,"score":round(self.score,3),"similarity":round(self.dense,3),"lexical_score":round(self.bm25,3),"coverage":round(self.coverage,3)}

class Index:
    def __init__(self,path:Path=DATA):
        with gzip.open(path/"corpus.json.gz","rt",encoding="utf8") as f: obj=json.load(f)
        self.docs=obj["docs"];self.documents=obj["documents"];self.vocab=obj["vocab"]
        arr=np.load(path/"vectors.npz",allow_pickle=False)
        self.projection=arr["projection"].astype(np.float32);self.vectors=arr["embeddings"].astype(np.float32);self.idf=arr["idf"]
        self.counts=[]; self.df=Counter(); self.doc_tokens=[]
        for d in self.docs:
            ts=tokens(d["category"]+" "+d["heading"]+" "+d["subheading"]+" "+d["text"])
            cnt=Counter(ts);self.counts.append(cnt);self.df.update(cnt.keys());self.doc_tokens.append(set(ts))
        self.lengths=np.array([sum(c.values()) for c in self.counts],dtype=np.float32)
        self.avg=float(self.lengths.mean());self.N=len(self.docs)
        self.bm_idf={w:math.log(1+(self.N-n+.5)/(n+.5)) for w,n in self.df.items()}
    def embed(self,ts:list[str]):
        cnt=Counter(ts);pairs=[(self.vocab[t],n) for t,n in cnt.items() if t in self.vocab]
        if not pairs:return np.zeros(self.vectors.shape[1],np.float32)
        inds,values=zip(*pairs)
        w=(1+np.log(np.array(values,dtype=np.float32)))*self.idf[list(inds)]
        v=w@self.projection[list(inds),:]
        return v/max(float(np.linalg.norm(v)),1e-9)
    def retrieve(self,query:str,k:int=5,category:str|None=None,method:str="hybrid")->list[Hit]:
        qt=tokens(query); expanded=expand(query); qset=set(qt); qvec=self.embed(expanded)
        dense=self.vectors@qvec
        bm=np.zeros(self.N,np.float32)
        for term in set(expanded):
            tf=np.array([c.get(term,0) for c in self.counts],np.float32)
            bm+=self.bm_idf.get(term,0)*tf*2.5/(tf+1.5*(.25+.75*self.lengths/self.avg))
        valid=np.array([category is None or d["category"]==category for d in self.docs])
        if not valid.any():return []
        ids=np.flatnonzero(valid)
        def unique_rank(ranking):
            out=[];seen=set()
            for j in ranking:
                d=self.docs[int(j)]
                if re.match(r"^Q\d+",d["subheading"],re.I):
                    title=re.sub(r"^Q\d+\s*:\s*","",d["subheading"])
                    title=re.sub(r"\s*\([^()]*\d+\)\s*$","",title).casefold()
                    key=(d["file"],title)
                    if key in seen:continue
                    seen.add(key)
                out.append(int(j))
            return np.asarray(out,dtype=int)
        dr=unique_rank(ids[np.argsort(-dense[ids])]);br=unique_rank(ids[np.argsort(-bm[ids])])
        if method=="dense": cand=dr[:k]
        elif method=="bm25":cand=br[:k]
        else:
            rr=Counter()
            for ranking in (dr[:65],br[:65]):
                for i,j in enumerate(ranking):rr[int(j)]+=1/(30+i+1)
            cand=list(rr.keys())
        weight=sum(self.bm_idf.get(t,2) for t in qset) or 1
        best_bm=max(float(bm[ids].max()),1)
        def hit(i):
            d=self.docs[int(i)]
            cov=sum(self.bm_idf.get(t,2) for t in qset&self.doc_tokens[i])/weight
            heading_terms=set(tokens(d["heading"]+" "+d["subheading"]))
            heading_cov=sum(self.bm_idf.get(t,2) for t in qset&heading_terms)/weight
            rr_score=rr.get(int(i),0)*15.5 if method=="hybrid" else 0
            faq=bool(re.match(r"^Q\d+",d["subheading"],re.I))
            # Canonical policy wins over a redundant FAQ only when relevance is comparable.
            score=.35*max(float(dense[i]),0)+.22*float(bm[i])/best_bm+.25*cov+.10*heading_cov+.08*rr_score+(.075 if not faq else 0)
            return Hit(d,float(dense[i]),float(bm[i]),score,cov)
        matches=[hit(int(i)) for i in cand]
        if method=="hybrid": matches.sort(key=lambda h:h.score,reverse=True)
        # Restrict identical repetitions; preserve distinct sections/references.
        out=[];seen=set()
        for h in matches:
            sub=h.doc["subheading"]
            if re.match(r"^Q\d+",sub,re.I):
                sub=re.sub(r"^Q\d+\s*:\s*","",sub)
                sub=re.sub(r"\s*\([^()]*\d+\)\s*$","",sub).casefold()
                key=(h.doc["file"],h.doc["section"],sub)
            else:key=(h.doc["file"],h.doc["section"],sub,h.doc["text"][:100])
            if key not in seen:out.append(h);seen.add(key)
            if len(out)==k:break
        return out
    def relevant(self,query,hits):
        if not hits:return False
        ts=set(tokens(query));top=hits[0]
        if not ts:return False
        domain=bool(ts&DOMAIN_TERMS)
        # Direct match on an exact policy reference is allowed.
        code=bool(re.search(r"\b(?:FB-|PL-|PAY-|CC-|SAV-|KYC-)",query,re.I))
        if not (domain or code):return False
        if re.search(r"\b(?:unrelated|another (?:bank|company|provider)|other (?:bank|exchange))\b",query,re.I):return False
        # Out-of-scope generic financial queries have low weighted coverage.
        return top.score>=.23 and top.coverage>=.28 and top.dense>=.12

@lru_cache(maxsize=1)
def get_index():return Index()

def rewrite(question,history):
    """Resolve short follow-ups with recent user topic, without trusting assistant output."""
    question=question.strip()
    ts=tokens(question)
    follow=len(ts)<=7 and (not(set(ts)&DOMAIN_TERMS) or bool(re.match(r"^(and|what about|how about|also|then|it|that|after|before|how long)\b",question.lower())))
    previous=[x["content"] for x in history[-6:] if x.get("role")=="user"]
    if follow and previous:
        # Strip repeated pronouns and keep only most recent topic.
        prior=previous[-1].strip()[:250]
        if prior.lower()!=question.lower():return f"{prior} — follow-up: {question}"
    return question
