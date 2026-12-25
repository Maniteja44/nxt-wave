"""Shared normalization and retrieval tokens."""
import re
import unicodedata

STOP = set("i me my mine we our you your is am are was were be been being a an the at in on of to for from by with and or as if it its this that these those can could should would will do does did have has had tell explain please what which when where how why who about much many any some get need want available does finbase".split())
TOKEN = re.compile(r"[a-z0-9]+(?:[.-][a-z0-9]+)*", re.I)
# Small domain vocabulary bridges common user terms and formal policy wording.
ALIASES = {
 "one":"1", "two":"2", "three":"3", "four":"4", "five":"5", "six":"6", "seven":"7", "fd":"fixed deposit", "fds":"fixed deposits", "senior":"senior citizen",
 "close":"closure foreclosure", "within":"before prior", "resetting":"reset registration", "penalty":"penalty charge", "soon":"time days issued generated", "become":"becomes transitions", "issued":"generated issue", "closing":"closure foreclosure", "closed":"closure foreclosure",
 "early":"premature prepayment", "refund":"reversal refund settlement",
 "failed":"failed failure", "reversed":"reversal", "upi":"upi payment",
 "noc":"no objection certificate", "kyc":"kyc customer verification",
 "salary":"salary income", "cibil":"cibil credit score", "emi":"emi repayment",
 "lounge":"airport lounge", "cashback":"cashback rewards",
 "aadhaar":"aadhaar aadhar", "pan":"pan permanent account number",
 "fraud":"fraud unauthorized", "unrecognised":"unauthorized", "unrecognized":"unauthorized",
 "freeze":"freeze block", "dormant":"dormant dormancy inactive",
 "interest":"interest rate", "fee":"fee charge", "fees":"fee charge",
 "charges":"charge fee", "charge":"charge fee", "penalty":"penalty charge",
 "limit":"limit maximum", "minimum":"minimum min", "maximum":"maximum max",
 "transfer":"transfer payment", "creditcard":"credit card", "savings":"savings account",
 "foreclose":"foreclosure", "foreclosed":"foreclosure",
 "gold":"digital gold", "sip":"sip systematic investment plan",
 "rewards":"reward cashback", "waived":"waiver", "waive":"waiver",
}

def clean(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    # PDF font maps the Indian currency symbol to a black square. Only fix
    # before an adjacent amount; leave all other symbols untouched.
    text = re.sub(r"[■�]\s*(?=\d)", "₹", text)
    return text.replace("**","").replace("\u00ad","").strip()

def tokens(text: str) -> list[str]:
    return [t for t in TOKEN.findall(clean(text).lower()) if t not in STOP and (len(t)>1 or t.isdigit())]

def expand(query: str) -> list[str]:
    ts=tokens(query)
    return ts + [x for t in ts for x in tokens(ALIASES.get(t,'')) if x not in ts]

def numbers(text: str) -> set[str]:
    """Canonicalize equivalent decimals while preserving currencies and percentages."""
    found=set()
    for m in re.finditer(r"(₹\s*)?(\d+(?:,\d+)*(?:\.\d+)?)(\s*%|\s?\+\s?GST)?",text,re.I):
        value=m[2].replace(",","")
        if "." in value:value=value.rstrip("0").rstrip(".")
        suffix=re.sub(r"\s+","",m[3] or "").lower()
        found.add(("₹" if m[1] else "")+value+suffix)
    return found
