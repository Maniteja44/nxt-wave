import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient
from app import app, rate
from finbase.retrieval import get_index
from scripts.extra_formats import supplement

class ExtensionTests(unittest.TestCase):
    def setUp(self):
        rate.clear()
        self.client=TestClient(app)

    def test_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name,content in [('memo.txt','Savings account minimum deposit is ₹250.'),
                                ('policy.md','# Transfers\nUPI payments can be made daily.'),
                                ('rates.csv','Account,Limit\nSavings,"₹1,000"')]:
                path=Path(tmp,name)
                path.write_text(content)
                docs,meta=supplement(path,'General')
                self.assertEqual(meta['chunks'],1)
                self.assertEqual(docs[0]['file'],name)
                self.assertEqual(docs[0]['location'],'block')
                if name.endswith('.md'):self.assertEqual(docs[0]['heading'],'Transfers')
                if name.endswith('.csv'):self.assertIn('Limit: ₹1,000',docs[0]['text'])

    def test_word_table_and_heading(self):
        from docx import Document
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp,'cards.docx')
            doc=Document()
            doc.add_heading('Credit cards',1)
            doc.add_paragraph('Review the charges before applying.')
            table=doc.add_table(rows=1,cols=2)
            table.cell(0,0).text='Annual fee'
            table.cell(0,1).text='₹900'
            doc.save(path)
            docs,meta=supplement(path,'Credit cards')
            self.assertEqual(meta['chunks'],2)
            self.assertEqual(docs[-1]['text'],'Annual fee | ₹900')
            self.assertEqual(docs[-1]['heading'],'Credit cards')

    def test_empty_and_malformed(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name,content in [('empty.txt',' '),('wrong.csv','a,b\n1,2,3')]:
                path=Path(tmp,name)
                path.write_text(content)
                with self.assertRaises(ValueError):supplement(path,'General')

    def test_cases(self):
        cases=self.client.get('/api/evaluation/cases').json()
        self.assertEqual(len(cases),42)
        self.assertEqual(sum(c['split']=='holdout' for c in cases),14)
        self.assertEqual(sum('file' not in c for c in cases),6)

    def test_unsupported_stream(self):
        with patch('app.generate_events') as model:
            response=self.client.post('/api/chat/stream',json={'question':'Book a hotel in Paris'})
            self.assertEqual(response.json()['data']['mode'],'abstained')
            model.assert_not_called()

    def stream(self,good,recover=False):
        question='What is the fixed deposit premature withdrawal penalty?'
        hits=get_index().retrieve(question,k=6)
        index,quote=next((i,line) for i,h in enumerate(hits,1) for line in h.doc['text'].splitlines() if '1.00%' in line)
        claim={'source':f'S{index}','quote':quote,'answer':'The penalty is 1.00%.' if good else 'The penalty is 99.99%.'}
        raw=json.dumps({'supported':True,'claims':[claim,claim]})
        def chunks():
            for i in range(0,len(raw),11):
                yield 'data: '+json.dumps({'choices':[{'delta':{'content':raw[i:i+11]}}]})
            yield 'data: [DONE]'
        http=MagicMock()
        retry_claim=dict(claim,answer=quote) if recover else claim
        reply=json.dumps({"supported":True,"claims":[retry_claim]})
        http.__enter__.return_value.post.return_value.json.return_value={"choices":[{"message":{"content":reply}}]}
        http.__enter__.return_value.stream.return_value.__enter__.return_value.iter_lines.return_value=chunks()
        with patch('finbase.generation.get_provider',return_value=('gemini','https://example.invalid','mock','mock')),patch('finbase.generation.httpx.Client',return_value=http):
            response=self.client.post('/api/chat/stream',json={'question':question})
        self.assertEqual(response.status_code,200)
        return [json.loads(line) for line in response.text.splitlines()]

    def test_incremental_claims(self):
        events=self.stream(True)
        self.assertEqual([e['event'] for e in events],['retrieved','claim','claim','final'])
        self.assertEqual(events[-1]['data']['mode'],'llm')

    def test_reject_invalid_before_stream(self):
        events=self.stream(False)
        self.assertEqual([e['event'] for e in events],['retrieved','final'])
        self.assertEqual(events[-1]['data']['mode'],'extractive')
        self.assertNotIn('99.99%',str(events))

    def test_unique_page_ids(self):
        import re
        ids=re.findall(r'\bid="([^"]+)"',self.client.get('/').text)
        self.assertEqual(len(ids),len(set(ids)))

    def test_stream_validation(self):
        self.assertEqual(self.client.post('/api/chat/stream',json={'question':' '}).status_code,422)
        self.assertEqual(self.client.post('/api/chat/stream',json={'question':'What is KYC?','category':'bad'}).status_code,422)

    def test_checked_retry(self):
        events=self.stream(False,True)
        self.assertEqual(events[-1]['data']['mode'],'llm')
        claim=events[-1]['data']['claims'][0]
        self.assertEqual(claim['text'],claim['quote'])
        self.assertNotIn('99.99%',str(events))
