import unittest
from finbase.retrieval import get_index
from finbase.fees import fee_context,complete_fee
from finbase.text import numbers
from finbase.generation import generate
from unittest.mock import patch

class Fees(unittest.TestCase):
    def context(self,when):
        q='What is the foreclosure charge for a personal loan closed '+when+' months?'
        return fee_context(q,get_index().retrieve(q,k=6))

    def test_tenure(self):
        hits=self.context("within 18")
        self.assertEqual(len(hits),2)
        self.assertIn("3.0%",hits[0].doc["text"])
        self.assertNotIn("1.5%",hits[0].doc["text"])
        self.assertIn("initial 6 months",hits[1].doc["text"])

    def test_lockout(self):
        hits=self.context("in 3")
        self.assertEqual(len(hits),1)
        self.assertIn("not permitted",hits[0].doc["text"])

    def test_longer_term(self):
        for n in (24,26):
            self.assertIn("1.5%",self.context("at "+str(n))[0].doc["text"])

    def test_figures(self):
        self.assertEqual(numbers("3.00 % on ₹1,000.00"),numbers("3% on ₹1000"))
        self.assertNotEqual(numbers("3%"),numbers("3"))
        self.assertNotEqual(numbers("1.50%"),numbers("15%"))

    def test_tax_and_rate(self):
        hits=self.context("at 18")
        claim={"source_id":hits[0].doc["id"],"text":"3% of outstanding principal plus 18% GST."}
        self.assertTrue(complete_fee([claim],hits))
        claim["text"]="18% of principal plus 3% GST."
        self.assertFalse(complete_fee([claim],hits))

    def test_fallback(self):
        q="What is the foreclosure charge for a personal loan closed within 18 months?"
        with patch('finbase.generation.get_provider',return_value=None):
            claims,mode,_,_=generate(q,get_index().retrieve(q,k=6))
        self.assertEqual(mode,'extractive')
        self.assertEqual(len(claims),2)
        self.assertIn("18% GST",claims[0]["text"])
