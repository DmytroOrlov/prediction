import unittest
from .news_claims import assertion,roles,affected_context,surprise_evidence
from .graph_api import GraphRepository

class ClaimTests(unittest.TestCase):
    def test_negated_sanctions(self):
        for text in ["Government will not impose oil export sanctions.",
                     "Government does not plan to announce oil export sanctions.",
                     "Government announces it will not impose oil export sanctions.",
                     "Government rejects proposal to impose oil export sanctions."]:
            self.assertEqual(assertion(text)[0],"DENIED",text)
    def test_negation_not_global(self):
        self.assertEqual(assertion("Government announces oil export sanctions, but will not raise tariffs.")[0],"ANNOUNCED")
        self.assertEqual(assertion("Bank of Japan raises interest rates, but does not plan to sell bonds.")[0],"OCCURRED")
    def test_rates(self):
        for text in ["BOJ raises interest rates, lays out bond taper plan.",
                     "Bank of Japan raises its key interest rate, aiming to curb yen's slide against the dollar.",
                     "Bank of Japan raises interest rates to 0.25%.",
                     "Bank of Japan surprises with 15bp hike, but bond purchase slowdown only gradual.",
                     "Bank of Japan surprises markets with new interest rate hike."]:
            self.assertEqual(assertion(text)[0],"OCCURRED",text)
        self.assertFalse(surprise_evidence("Bank of Japan raises its key interest rate"))
        self.assertTrue(surprise_evidence("Bank of Japan surprises markets with a hike"))
    def test_geo_roles(self):
        g=GraphRepository.load()
        self.assertIsNone(affected_context(roles(g,"Japan announces new tariffs.")))
        m=roles(g,"Government announces sanctions against Venezuela.")
        self.assertEqual(affected_context(m)["geo_id"],"GEO:ISO:VE")
