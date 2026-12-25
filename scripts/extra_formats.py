"""Read trusted local supplements without uploading source material."""
import csv
import hashlib
import re
from finbase.text import clean

FORMATS={".md",".txt",".csv",".docx"}

def blocks(path):
    suffix=path.suffix.lower()
    if suffix==".docx":
        from docx import Document
        from docx.table import Table
        for item in Document(path).iter_inner_content():
            if isinstance(item,Table):
                for row in item.rows:
                    yield False," | ".join(cell.text for cell in row.cells)
            else:
                yield item.style.name.startswith("Heading"),item.text
    elif suffix==".csv":
        with path.open(encoding="utf-8-sig",newline="") as stream:
            reader=csv.reader(stream)
            fields=next(reader,[])
            for row in reader:
                if not row:continue
                if len(row)!=len(fields):raise ValueError(f"Malformed CSV row {reader.line_num}")
                yield False," | ".join(f"{name}: {value}" for name,value in zip(fields,row))
    elif suffix in {".txt",".md"}:
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            heading=re.match(r"^#{1,6}\s+(.+)",line)
            yield bool(heading),heading.group(1) if heading else line
    else:raise ValueError(f"Unsupported source: {path.name}")

def supplement(path,category):
    digest=hashlib.sha256(path.read_bytes()).hexdigest()
    title=path.stem.replace("_"," ")
    code="SUP-"+hashlib.sha256(path.name.encode()).hexdigest()[:12]
    docs=[]
    heading=title
    for position,(is_heading,raw) in enumerate(blocks(path),1):
        line=clean(raw)
        if not line:continue
        if is_heading:
            heading=line
            continue
        words=line.split()
        for start in range(0,len(words),235):
            docs.append(dict(id=f"{code}-{len(docs)+1:04d}",file=path.name,
                category=category,title=title,code=code,section=heading,heading=heading,
                subheading="",page=position,page_end=position,location="block",
                text=" ".join(words[start:start+235])))
    if not docs:raise ValueError(f"No usable text: {path.name}")
    return docs,dict(title=title,file=path.name,category=category,code=code,pages=0,
                     chunks=len(docs),sha256=digest)
