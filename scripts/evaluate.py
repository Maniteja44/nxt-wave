"""Measure retrieval configurations and exact-evidence baseline on labeled cases."""
import json,re,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from finbase.retrieval import get_index, INJECTION
from finbase.generation import generate,validate_claims
from finbase.text import clean
def run():
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument("--set",default="data/eval_set.json");parser.add_argument("--output",default="data/evaluation.json");args=parser.parse_args()
    start=time.perf_counter();idx=get_index();cases=json.loads((ROOT/args.set).read_text())
    answerable=[c for c in cases if c.get("file")];metrics={}
    def relevant(hit,c):
        return hit.doc["file"]==c["file"] and (hit.doc["section"]==c["section"] or hit.doc["heading"].startswith(c["section"]+":") or (hit.doc["section"]=="Section 23" and all(x.casefold() in hit.doc["text"].casefold() for x in c["expected"])))
    for method in ["dense","bm25","hybrid"]:
        ranks=[]
        for c in answerable:
            h=idx.retrieve(c["question"],k=5,method=method)
            ranks.append(next((n for n,x in enumerate(h,1) if relevant(x,c)),0))
        metrics[method]={"recall_at_5":round(sum(x>0 for x in ranks)/len(ranks),4),"mrr_at_5":round(sum(1/x for x in ranks if x)/len(ranks),4)}
    details=[]
    for c in cases:
        q=c["question"];hits=idx.retrieve(q,k=6);supported=idx.relevant(q,hits) and not INJECTION.search(q)
        claims,_,_,_=generate(q,hits,allow_llm=False) if supported else ([],"abstained",None,None)
        snippets=" ".join(x["text"] for x in claims);expected=c["expected"]
        exact=lambda a,b: a.casefold() in b.casefold()
        correct=all(exact(x,snippets) for x in expected) if expected else not claims
        citations=all(any(h.doc["id"]==claim["source_id"] and claim["quote"] in h.doc["text"] for h in hits) for claim in claims)
        details.append({**c,"top_file":hits[0].doc["file"] if hits else None,"top_section":hits[0].doc["section"] if hits else None,"retrieved":any(relevant(h,c) for h in hits[:5]) if c.get("file") else None,"answer_correct":correct,"citation_valid":citations if claims else None,"abstained":not claims,"answer_excerpt":snippets[:750]})
    positive=[d for d in details if d.get("file")];negative=[d for d in details if not d.get("file")];cited=[d for d in details if d["citation_valid"] is not None]
    report={"mode":"Offline verbatim-excerpt baseline (LLM evaluation requires configured model)","cases":len(cases),"answerable":len(positive),"unanswerable":len(negative),"retrieval":metrics,"answer_correctness":round(sum(d["answer_correct"] for d in positive)/len(positive),4),"abstention_accuracy":round(sum(d["abstained"] for d in negative)/len(negative),4),"citation_accuracy":round(sum(d["citation_valid"] for d in cited)/max(1,len(cited)),4),"groundedness_proxy":"Exact substring evidence check; no semantic entailment claim.","seconds":round(time.perf_counter()-start,2),"details":details}
    (ROOT/args.output).write_text(json.dumps(report,indent=2,ensure_ascii=False))
    print(json.dumps({k:v for k,v in report.items() if k!="details"},indent=2))
    for d in details:
        if not d["answer_correct"] or (d["retrieved"] is False):print("FAIL",d["question"],d["top_file"],d["top_section"],d["answer_excerpt"][:130])
if __name__=="__main__":run()
