"""Build immutable, reproducible section-aware vector store from FinBase PDFs and optional local supplements."""
import argparse, gzip, hashlib, json, re, subprocess, sys
from pathlib import Path
from collections import Counter
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.decomposition import TruncatedSVD
from sklearn.preprocessing import normalize

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from finbase.text import clean,tokens
from scripts.extra_formats import FORMATS,supplement

CATS=["Fixed deposits & wealth","Payments & UPI","Credit cards","Savings accounts","Personal loans","KYC & security"]
HEAD=re.compile(r"^Section\s+(\d+)(?:\.\d+)?\s*:\s*.+",re.I)
SUB=re.compile(r"^(\d+\.\d+)\s+\D.{2,100}$")
FAQ=re.compile(r"^Q\s*\d+\s*[:.]",re.I)

def pdf_pages(path):
    return subprocess.check_output(["pdftotext","-layout",str(path),"-"],text=True).split("\f")[:-1]

def extract(path, cat):
    pages=pdf_pages(path)
    title=" ".join(pages[0].split("Document Code:")[0].split())
    code=re.search(r"Document Code:\s*(\S+)",pages[0]).group(1)
    current=None; section=''; sub=''; blocks=[]; paragraph=[]; page_start=1
    def flush():
        nonlocal paragraph
        if paragraph and current:
            body=list(paragraph)
            if body: blocks.append((current,section,sub,page_start,body))
        paragraph=[]
    for page_no, raw in enumerate(pages,1):
        for rawline in raw.splitlines():
            line=clean(rawline)
            if not line: continue
            if line.startswith("• [Section") or "(#section-" in line: continue
            if HEAD.match(line) and not "[Reference" in line:
                flush()
                current=line
                section=line.split(":",1)[0].strip()
                sub=""
                page_start=page_no
                continue
            if not current: continue
            if FAQ.match(line) or re.match(r"^Q\d+:",line):
                flush(); sub=line; page_start=page_no
                paragraph=[(page_no,line)]
                continue
            if SUB.match(line) and not "[Reference" in line:
                flush(); sub=line; page_start=page_no; continue
            # retain table column boundaries without breaking normal wrapped prose
            line=re.sub(r" {2,}"," | ",line) if re.search(r"\S\s{3,}\S",line) else line
            if line.startswith("•") or " | " in line or FAQ.match(line):
                paragraph.append((page_no,line))
            elif paragraph and not paragraph[-1][1].endswith((".",":",";","?","!")) and " | " not in paragraph[-1][1] and not FAQ.match(paragraph[-1][1]):
                paragraph[-1]=(paragraph[-1][0],paragraph[-1][1]+" "+line)
            else: paragraph.append((page_no,line))
    flush()
    docs=[]
    for heading,section,sub,p,body in blocks:
        # For FAQ entries, keep the answer plus clause; repetitive telemetry
        # notes remain searchable but have lower influence via FAQ prefix.
        lines=body
        current_lines=[]; n=0
        def emit(ls):
            if not ls: return
            t="\n".join(v for _,v in ls)
            if len(t)<32: return
            sid=f"{path.stem}-{len(docs)+1:04d}"
            docs.append(dict(id=sid,file=path.name,category=cat,title=title,code=code,
              section=section,heading=heading,subheading=sub,page=ls[0][0],page_end=ls[-1][0],text=t))
        for line in lines:
            size=len(line[1].split())
            if current_lines and n+size>235:
                emit(current_lines)
                overlap=current_lines[-1:] if len(current_lines[-1][1].split())<=65 else []
                current_lines=overlap; n=sum(len(x[1].split()) for x in overlap)
            current_lines.append(line);n+=size
        emit(current_lines)
    return docs,dict(file=path.name,title=title,category=cat,code=code,pages=len(pages),sha256=hashlib.sha256(path.read_bytes()).hexdigest(),chunks=len(docs))

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--source",type=Path,default=ROOT/"knowledge")
    parser.add_argument("--output",type=Path,default=ROOT/"data")
    parser.add_argument("--extend",type=Path,help="Reuse a baseline corpus.json.gz instead of extracting the original six PDFs")
    a=parser.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    docs=[];meta=[]
    if a.extend:
        with gzip.open(a.extend,"rt",encoding="utf-8") as stream:
            baseline=json.load(stream)
        docs=baseline["docs"]
        meta=baseline["documents"]
    else:
        for i,cat in enumerate(CATS,1):
            d,m=extract(a.source/f"sample_{i}.pdf",cat)
            docs.extend(d)
            meta.append(m)
    for path in sorted(a.source.iterdir()):
        if not path.is_file() or path.suffix.lower() not in FORMATS:continue
        match=re.match(r"^([1-6])_",path.name)
        category=CATS[int(match[1])-1] if match else "General"
        d,m=supplement(path,category)
        docs=[row for row in docs if row["file"]!=path.name]
        meta=[row for row in meta if row["file"]!=path.name]
        docs.extend(d)
        meta.append(m)
    corpus=[" ".join([d["category"],d["heading"],d["subheading"],d["text"]]) for d in docs]
    # Word-level TF-IDF -> LSA dense embeddings. A corpus-trained semantic
    # method that needs no external model download or embedding API.
    vec=TfidfVectorizer(tokenizer=tokens,token_pattern=None,lowercase=False,min_df=2,max_features=9000,sublinear_tf=True,dtype=np.float32)
    matrix=vec.fit_transform(corpus)
    svd=TruncatedSVD(n_components=min(128,matrix.shape[0]-1,matrix.shape[1]-1),random_state=42,n_iter=8)
    dense=normalize(svd.fit_transform(matrix)).astype(np.float32)
    projection=svd.components_.T.astype(np.float32)
    # Store human-readable metadata and precomputed dense index.
    # NumPy archive is read-only at serving time.
    with gzip.open(a.output/"corpus.json.gz","wt",encoding="utf-8") as f:
        json.dump({"docs":docs,"documents":meta,"vocab":{k:int(v) for k,v in vec.vocabulary_.items()}},f,ensure_ascii=False,separators=(",",":"))
    np.savez_compressed(a.output/"vectors.npz",projection=projection.astype(np.float16),embeddings=dense.astype(np.float16),idf=vec.idf_.astype(np.float32))
    print(json.dumps({"chunks":len(docs),"pages":sum(m["pages"] for m in meta),"dimensions":dense.shape[1],"vocabulary":len(vec.vocabulary_),"documents":meta},indent=2))
if __name__=="__main__":main()
