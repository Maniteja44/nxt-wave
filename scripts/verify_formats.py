"""Build a temporary mixed-format index and verify retrieval without altering production."""
from tempfile import TemporaryDirectory
from pathlib import Path
from docx import Document
import subprocess,sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from finbase.retrieval import Index
with TemporaryDirectory() as tmp:
    folder=Path(tmp)
    (folder/'1_note.txt').write_text('Amber Cedar fixed deposit receipts can be reviewed online.')
    (folder/'2_policy.md').write_text('# Orchid UPI\nOrchid UPI verification requires approval in the app.')
    (folder/'3_fees.csv').write_text('Card,Service\nViolet credit card,Violet cashback summary')
    d=Document()
    d.add_heading('Indigo banking',1)
    d.add_paragraph('Indigo savings account statements are printable.')
    d.save(folder/'4_info.docx')
    subprocess.run([sys.executable,str(ROOT/'scripts/ingest.py'),'--extend',str(ROOT/'data/corpus.json.gz'),'--source',tmp,'--output',tmp],stdout=subprocess.DEVNULL,check=True)
    idx=Index(folder)
    print(len(idx.documents),'documents',len(idx.docs),'chunks')
    for q,ext in [('Amber Cedar fixed deposit receipts','txt'),('Orchid UPI verification','md'),('Violet credit card cashback','csv'),('Indigo savings account statements','docx'),('Failed UPI payment reversal','pdf')]:
        hits=idx.retrieve(q)
        print(ext,hits[0].doc['file'],idx.relevant(q,hits))
        assert hits[0].doc['file'].endswith('.'+ext) and idx.relevant(q,hits)
