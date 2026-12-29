"""Offline tests; never contact BFRO."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pull_bfro_full import CachedClient, canonical, index_url, save
from scrape_bfro import access_challenge, parse_report, safe_url, ReportUnavailable


class PullTests(unittest.TestCase):
    def test_challenge_vs_witness_narrative(self):
        self.assertFalse(access_challenge("<title>BFRO Report 3200</title><p>It wasn't but just a moment after getting our food out.</p>"))
        self.assertTrue(access_challenge("<title>Just a moment...</title><p>Please wait</p>"))
        self.assertTrue(access_challenge("<h1>Access denied</h1>"))
        self.assertTrue(access_challenge('<script src="/cdn-cgi/challenge-platform/x"></script>'))

    def test_transient_windows_write_lock(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "status.json"
            original = Path.replace
            calls = []
            def sometimes_locked(source, target):
                calls.append(1)
                if len(calls) == 1:
                    raise PermissionError("Transient local lock")
                return original(source, target)
            with patch.object(Path, "replace", sometimes_locked), patch("pull_bfro_full.time.sleep"):
                save(path, {"status": "running"})
            self.assertEqual(json.loads(path.read_text()), {"status": "running"})
            self.assertEqual(len(calls), 2)

    def test_scope_and_all_classes(self):
        self.assertEqual(canonical("http://bfro.net/GDB/show_county_reports.asp?state=AK&county=X&Show=A#top"),
                         "https://www.bfro.net/gdb/show_county_reports.asp?county=X&show=AB&state=ak")
        self.assertTrue(index_url("https://www.bfro.net/gdb/newadd.asp"))
        self.assertFalse(index_url("https://www.bfro.net/gdb/comments.asp"))
        with self.assertRaises(ValueError):
            safe_url("https://example.org/GDB/show_report.asp?id=637")

    def test_five_per_second_ceiling(self):
        with tempfile.TemporaryDirectory() as folder:
            client = CachedClient(Path(folder), 5)
            client.last = 100
            with patch("pull_bfro_full.time.monotonic", return_value=100.05), patch("pull_bfro_full.time.sleep") as sleep, patch("pull_bfro_full.random.uniform", return_value=0):
                client.pause()
                self.assertAlmostEqual(sleep.call_args.args[0], .15)
            client.delay = 10  # Published robots delay overrides the requested rate.
            with patch("pull_bfro_full.time.monotonic", return_value=100.05), patch("pull_bfro_full.time.sleep") as sleep, patch("pull_bfro_full.random.uniform", return_value=0):
                client.pause()
                self.assertAlmostEqual(sleep.call_args.args[0], 10)

    def test_stop_file(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "STOP").touch()
            with self.assertRaises(InterruptedError):
                CachedClient(root / "cache", 5).pause()

    def test_cache_resume_without_requests(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            client = CachedClient(root, 5)
            url = "https://www.bfro.net/GDB/show_report.asp?id=637"
            key = hashlib.sha256(url.encode()).hexdigest()
            raw = b"<html>cached</html>"
            (root / (key + ".html")).write_bytes(raw)
            save(root / (key + ".json"), {"status": 200, "html": raw.decode(), "provenance": {
                "snapshot": key + ".html", "sha256": hashlib.sha256(raw).hexdigest()}})
            with patch.object(client, "get", side_effect=AssertionError("Network forbidden")):
                self.assertEqual(client.page(url)["html"], raw.decode())
            (root / (key + ".html")).write_bytes(b"changed")
            with self.assertRaises(RuntimeError):
                client.page(url)

    def test_parser_retains_date_precision_and_rejects_wrong_report(self):
        html = "<title>Example report</title><p>Report #637 (Class A)</p><p><span class=field>YEAR:</span> 2000</p><p><span class=field>MONTH:</span> June</p><p><span class=field>STATE:</span> Alaska</p><p><span class=field>OBSERVED:</span> A reported encounter.</p>"
        result = parse_report(html, 637)
        self.assertNotIn("date", result["source_fields"])
        self.assertIsNone(result["position"])
        with self.assertRaises(ValueError):
            parse_report(html, 638)

    def test_nested_labels_stay_in_narrative_and_named_followup_is_separate(self):
        html = """<title>Example</title><p>Report #637 (Class A)</p>
        <p><span class="field">YEAR:</span>2000</p><p><span class='field'>STATE:</span>Alaska</p>
        <p><span class=field>OBSERVED:</span>First account.<br>OBSERVED: Update. YEAR: 2001.</p>
        <p><span class=field>ENVIRONMENT:</span>Forest.</p><hr>
        <p>Follow-up investigation report by BFRO Investigator Example Person:</p>
        <blockquote>Independent follow-up text.</blockquote><p>Explanation of the report classification system</p>"""
        result = parse_report(html, 637)
        self.assertEqual(result['source_fields']['year'], '2000')
        self.assertIn('YEAR: 2001', result['source_fields']['observed'])
        self.assertEqual(result['source_fields']['environment'], 'Forest.')
        self.assertEqual(result['follow_up'], 'Independent follow-up text.')

    def test_missing_published_field_is_explicit_not_invented(self):
        result = parse_report('<p>Report #637 (Class A)</p><span class=field>YEAR:</span> <p><span class=field>STATE:</span>Alaska</p>', 637)
        self.assertEqual(result['source_missing_fields'], ['year', 'observed'])
        self.assertEqual(result['source_fields']['year'], '')
        self.assertNotIn('observed', result['source_fields'])

    def test_soft_not_found_does_not_use_stale_title(self):
        html = '<title>BFRO Report 26767: Old title</title>Sorry--Report \'26767\' was not found.'
        with self.assertRaises(ReportUnavailable):
            parse_report(html, 26767)

    def test_saved_live_sample(self):
        sample = Path(__file__).resolve().parents[1] / "data/analysis/bfro-refresh/20260914T233102643297Z/report-637.html"
        if not sample.exists():
            self.skipTest("Local live sample unavailable")
        result = parse_report(sample.read_bytes().decode("windows-1252"), 637)
        self.assertEqual(result["source_fields"]["date"], "16")
        self.assertEqual(result["source_fields"]["state"], "Alaska")
        self.assertIn("Bryan Turner", result["follow_up"])


if __name__ == "__main__":
    unittest.main()
