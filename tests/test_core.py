import unittest
from sourceatlas_mcp.core import *

A = {"title":"Reference A","url":"https://example.org/report?utm_campaign=a&id=1#section","publisher":"Research Lab","published":"2024-01-01","kind":"primary"}
B = {"title":"Reference B","url":"https://EXAMPLE.org:443/report?id=1","doi":"10.1234/example","published":"2024-01-02"}
C = {"title":"Reference C","doi":"https://doi.org/10.1234/EXAMPLE"}
class CoreTests(unittest.TestCase):
    def test_normalization(self):
        self.assertEqual(normalize_record(A)["url"],"https://example.org/report?id=1")
        self.assertEqual(normalize_record(C)["doi"],"10.1234/example")
    def test_merge_transitive_and_conflicts(self):
        out=organize([A,B,C])
        self.assertEqual(out["unique_count"],1)
        self.assertEqual(out["groups"][0]["member_indexes"],[0,1,2])
        self.assertEqual(out["groups"][0]["conflicts"]["published"],["2024-01-01","2024-01-02"])
    def test_bad_urls(self):
        for url in ("file:///tmp/ref","http://localhost/a","http://127.0.0.1/a","https://user:pass@example.org/","https://example.org:123/path"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                normalize_url(url)
    def test_recency(self):
        for rec,expected in [(A,"stale"),(C,"missing"),({**A,"published":"2026-01-01"},"future")]:
            self.assertEqual(recency([rec],"2025-01-01",30)["items"][0]["recency"],expected)
        self.assertEqual(recency([A,B],"2025-01-01")["items"][0]["recency"],"conflicting")
    def test_markdown(self):
        out=evidence_table([{**A,"title":"A | <b> [unsafe](x)"}])
        self.assertIn("&#124;",out)
        self.assertNotIn("<b>",out)
        self.assertEqual(citation(C),"Reference C. Publisher not supplied. Date not supplied. https://doi.org/10.1234/example")
    def test_validation(self):
        for record in [{"title":"X"},{"title":"X","url":"https://example.org","published":"2025-02-29"},{**A,"extra":True},{**A,"kind":"made-up"}]:
            with self.assertRaises(ValueError):
                normalize_record(record)
        with self.assertRaises(ValueError):
            organize([A]*101)
        with self.assertRaises(ValueError):
            normalize_record({"title":"X","url":"https://doi.org/10.1234/x","doi":"10.1234/y"})

    def test_query_encoding_not_lossy(self):
        self.assertEqual(normalize_url("https://example.org/x?q=%C3%A9"), "https://example.org/x?q=%C3%A9")
        with self.assertRaises(ValueError):
            normalize_url("https://example.org/x?q=%FF")

    def test_recency_links_members_without_arbitrary_conflicting_age(self):
        report = recency([C, A, B, {"title":"Other", "url":"https://example.net"}], "2025-01-01")
        conflicting, missing = report["items"]
        self.assertEqual(conflicting["member_indexes"], [0, 1, 2])
        self.assertEqual(conflicting["recency"], "conflicting")
        self.assertIsNone(conflicting["age_days"])
        self.assertEqual(missing["member_indexes"], [3])
        self.assertEqual(recency([A], "2025-01-01")["items"][0]["age_days"], 366)
