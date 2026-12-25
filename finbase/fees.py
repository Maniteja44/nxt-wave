"""Narrow single-tenure foreclosure questions to authoritative policy lines."""
import re
from dataclasses import replace

BAND=re.compile(r"Foreclosure Charge \((<|>=)\s*(\d+) Months\)",re.I)
LOCK=re.compile(r"not permitted within the initial (\d+) months",re.I)

def fee_context(question,hits):
    if re.search(r"processing (fee|charge)",question,re.I) and re.search(r"\bloan\b",question,re.I) and not re.search(r"foreclos|waiv|refund|compare|stamp|mandate|interest rate|penalty",question,re.I):
        for hit in hits:
            doc=hit.doc
            if doc["category"]!="Personal loans":continue
            lines=[x.lstrip("• ").strip() for x in doc["text"].splitlines()]
            fee=[x for x in lines if x.lower().startswith("standard processing fee")]
            tax=[x for x in lines if "gst" in x.lower() and "processing fee" in x.lower()]
            if len(fee)==len(tax)==1:
                return [replace(hit,doc={**doc,"text":x}) for x in (fee[0],tax[0])]
        return None
    if not re.search(r"\bforeclos\w*",question,re.I):return None
    if re.search(r"part.payment|part.prepayment|compare|how to|procedure|documents|waiv",question,re.I):return None
    durations=re.findall(r"\b(\d+)\s*months?\b",question,re.I)
    if len(durations)!=1 or len(re.findall(r"\b\d+\b",question))!=1:return None
    months=int(durations[0])
    if not months:return None
    selected=[]
    locks=[]
    for hit in hits:
        doc=hit.doc
        if doc["category"]!="Personal loans" or doc["section"]=="Section 23":continue
        for raw in doc["text"].splitlines():
            line=raw.lstrip("• ").strip()
            band=BAND.match(line)
            lock=LOCK.search(line)
            if lock and "foreclosure" in line.lower():
                locks.append((int(lock[1]),hit,line))
            if band and ((months<int(band[2]))==(band[1]=="<")):
                selected.append((hit,line))
    if len(locks)!=1 or len(selected)!=1:return None
    limit,lock_hit,lock_line=locks[0]
    if months<=limit:
        if re.search(r"\bafter\b",question,re.I) and months==limit:return None
        rules=[(lock_hit,lock_line)]
    else:
        rules=list(selected)
        if re.search(r"\b(within|before|first)\b",question,re.I):
            if selected[0][1].lower().startswith("foreclosure charge (>="):return None
            rules.append((lock_hit,lock_line))
    return [replace(hit,doc={**hit.doc,"text":line}) for hit,line in rules]

def complete_fee(claims,hits):
    """Require the fee, tax and any applicable restriction in the response."""
    from .text import numbers
    if hits[0].doc["text"].lower().startswith("standard processing fee"):
        return all(any(c["source_id"]==hit.doc["id"] and c["quote"] in hit.doc["text"]
                       and numbers(hit.doc["text"])<=numbers(c["text"])
                       and ("gst" not in hit.doc["text"].lower() or "gst" in c["text"].lower())
                       for c in claims) for hit in hits)
    by_id={c["source_id"]:c for c in claims}
    for hit in hits:
        line=hit.doc["text"]
        c=by_id.get(hit.doc["id"])
        if not c:return False
        answer=c["text"].lower()
        if LOCK.search(line):
            if not re.search(r"not permitted|cannot|not allowed|prohibited|not possible",answer):return False
            if not numbers(line)<=numbers(answer) or "month" not in answer:return False
        elif BAND.match(line):
            if not {x for x in numbers(line) if x.endswith("%")}<=numbers(answer):return False
            def rates(text):
                return [numbers(x).pop() for x in re.findall(r"\d+(?:\.\d+)?\s*%",text)]
            if rates(answer)!=rates(line):return False
            if "gst" not in answer or "principal" not in answer:return False
    return True
