"""Offline contract tests. No credentials, API calls or paid access required."""
import contextlib
from datetime import datetime, timedelta, timezone
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import urllib.error

import ingest_sources as ingest


NOW = datetime(2026, 10, 8, 12, tzinfo=timezone.utc)


class FixtureClient:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.calls = 0
        self.requests = []

    def request(self, url, params=None, headers=None, form=None):
        self.calls += 1
        self.requests.append((url, params))
        value = next(self.responses)
        if isinstance(value, Exception):
            raise value
        return value


def source(platform="youtube", **values):
    return {"id": "test-" + platform, "platform": platform, "enabled": True,
            "handle": "Example", "subreddit": "bigfoot", **values}


def credentials(platform):
    return {key: "secret-value" for key in ingest.CREDENTIALS[platform]}


CHANNEL = "UC" + "a" * 22


def atom(channel=CHANNEL, **extra):
    return source(channel_id=channel, transport="atom", **extra)


def feed(entries, channel=CHANNEL):
    xml = [f'<feed xmlns="http://www.w3.org/2005/Atom" xmlns:yt="http://www.youtube.com/xml/schemas/2015" '
           f'xmlns:media="http://search.yahoo.com/mrss/"><yt:channelId>{channel}</yt:channelId>']
    for letter, day in entries:
        xml.append(f'<entry><yt:channelId>{channel}</yt:channelId><yt:videoId>{letter * 11}</yt:videoId>'
                   f'<title>Report &amp; discussion {letter}</title><published>2026-10-{day:02}T10:30:00-06:00</published>'
                   '<media:group><media:description>Metadata only</media:description>'
                   '<media:content url="https://example.com/never" /></media:group></entry>')
    return (''.join(xml) + '</feed>').encode()


class IngestTests(unittest.TestCase):
    def test_publisher_feed_only_stores_metadata_from_expected_blog(self):
        prefix = "tag:blogger.com,1999:blog-" + ingest.RMSO_BLOG
        href = "https://rmsobigfoot.blogspot.com/2026/12/report-title.html"
        body = (f'<feed xmlns="http://www.w3.org/2005/Atom"><id>{prefix}</id>'
                f'<entry><id>{prefix}.post-12345</id><link rel="alternate" href="{href}"/>'
                '<title>Report title</title><published>2026-12-11T07:36:19.370-08:00</published>'
                '<content type="html">Do not cache article text</content></entry></feed>').encode()
        blog = source("web", transport="atom", blog_id=ingest.RMSO_BLOG, feed_url=ingest.RMSO_FEED)
        with self.assertRaises(ingest.IngestError):
            ingest.gate({**blog, "feed_url": "https://example.org/"}, {})
        for invalid in (body.replace(b"blog-", b"other-"), body.replace(b".post-", b".other-"),
                        body.replace(b"rmsobigfoot.blogspot.com", b"example.com")):
            with self.assertRaises(ingest.IngestError):
                ingest.read_publisher_feed(invalid)
        with tempfile.TemporaryDirectory(dir=ingest.ROOT / "data") as directory:
            root = Path(directory)
            ingest.save_json(root / "config.json", {"version": 1, "sources": [atom(), blog, source("x")]})
            args = ["--config", str(root / "config.json"), "--data-dir", str(root / "cache"), "--watch-publishers"]
            with patch.object(ingest, "load_env", side_effect=AssertionError("No credentials")), \
                    patch("urllib.request.OpenerDirector.open", return_value=io.BytesIO(body)) as request, \
                    contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(ingest.main(args), 0)
            self.assertEqual(request.call_count, 1)
            self.assertEqual(request.call_args[0][0].full_url, ingest.RMSO_FEED)
            response = json.loads(output.getvalue())
            self.assertEqual(response[0]["coverage"]["new_post_ids"], [])
            self.assertEqual(response[0]["coverage"]["newest_publication"], "2026-12-11T15:36:19.370000Z")
            text = (root / "cache/test-web/records.json").read_text()
            self.assertEqual(json.loads(text)[0]["url"], href)
            self.assertEqual(json.loads(text)[0]["id"], "12345")
            self.assertIsNone(json.loads(text)[0]["encounter_date"])
            self.assertNotIn("Do not cache", text)

    def test_atom_requires_channel_identity_and_no_secrets(self):
        self.assertEqual(ingest.gate(atom(), {}), "Example")
        with self.assertRaisesRegex(ingest.IngestError, "pinned"):
            ingest.gate(atom(channel=None), {})
        with self.assertRaisesRegex(ingest.IngestError, "disabled"):
            ingest.gate(atom(enabled=False), {})
        client = FixtureClient([feed([("a", 3), ("b", 4), ("b", 4)])])
        rows, deleted, result = ingest.scan(atom(), credentials("youtube"), client, 1, 1, {})
        self.assertEqual(client.requests, [(ingest.YOUTUBE_FEED, {"channel_id": CHANNEL})])
        self.assertEqual(deleted, set())
        self.assertEqual(result["items_observed"], 2)
        self.assertTrue(result["scan_capped"])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["id"], "b" * 11)
        self.assertEqual(rows[0]["title"], "Report & discussion b")
        self.assertEqual(rows[0]["description"], "Metadata only")
        self.assertEqual(rows[0]["published_at"], "2026-10-04T16:30:00Z")
        self.assertIsNone(rows[0]["encounter_date"])
        self.assertNotIn("never", str(rows))

    def test_atom_rejects_changed_publisher_bad_metadata_and_xml_declarations(self):
        sample = feed([("a", 4)])
        other_id = ("UC" + "2" * 22).encode()
        for response in (
            sample.replace(CHANNEL.encode(), other_id, 1),
            sample.replace(CHANNEL.encode(), other_id).replace(other_id, CHANNEL.encode(), 1),
            sample.replace(b"a" * 11 + b"</yt:videoId>", b"invalid</yt:videoId>"),
            sample.replace(b"2026-10", b"November"),
            b'<!DOCTYPE feed [<!ENTITY t "text">]>' + sample, b"<html>denied</html>", b"\xff",
        ):
            with self.subTest(response=response[:20]), self.assertRaises(ingest.IngestError):
                ingest.read_feed(response, CHANNEL)

    def test_atom_uses_id_cursor_across_expiry_without_duplicating_or_reannouncing(self):
        with tempfile.TemporaryDirectory(dir=ingest.ROOT / "data") as directory:
            args = ingest.parser().parse_args(["--data-dir", directory, "--max-items", "15"])
            client = FixtureClient([
                feed([("b", 2), ("a", 1)]),
                feed([("b", 2), ("c", 3)]),
                feed([("b", 2), ("a", 1), ("c", 3)]),
                feed([("d", 4)]), b"malformed",
            ])
            def poll(day):
                return ingest.run_source(atom(), args, {}, client, NOW + timedelta(days=day))["coverage"]
            self.assertEqual(poll(0)["new_video_ids"], [])
            second = poll(1)
            self.assertFalse(second["baseline"])
            self.assertTrue(second["previous_newest_seen"])
            self.assertEqual(second["new_video_ids"], ["c" * 11])
            self.assertEqual(poll(2)["new_video_ids"], [])
            self.assertTrue(poll(3)["possible_gap"])
            with self.assertRaises(ingest.IngestError):
                poll(4)
            folder = Path(directory) / "test-youtube"
            state = ingest.load_json(folder / "state.json", {})
            self.assertEqual(state["status"], "failed")
            self.assertEqual(state["last_success_at"], ingest.stamp(NOW + timedelta(days=3)))
            self.assertEqual(state["requests"], 1)
            self.assertEqual(state["recent_video_ids"][0], "d" * 11)
            self.assertEqual(ingest.load_json(folder / "records.json", None), [])

    def test_public_watch_covers_configured_channels_without_api_credentials(self):
        feeds = [s for s in ingest.load_sources(ingest.ROOT / "config/source-streams.json")
                 if s["enabled"] and s["platform"] == "youtube" and ingest.is_feed(s)]
        self.assertEqual({s["channel_id"] for s in feeds if s.get("publisher_group") == "thinkerthunker"},
                         {"UCO1tABYyf7OHwv5hNIyckzQ", "UC_2IwGWNLONpSnRWOrQXteg"})
        with tempfile.TemporaryDirectory(dir=ingest.ROOT / "data") as directory:
            args = ["--watch-youtube", "--data-dir", directory]
            responses = [io.BytesIO(feed([("a", 1)], s["channel_id"])) for s in feeds]
            with patch.object(ingest, "load_env", side_effect=AssertionError("No credentials")), \
                    patch("urllib.request.OpenerDirector.open", side_effect=responses) as request, \
                    patch.object(ingest.time, "sleep"), contextlib.redirect_stdout(io.StringIO()) as output:
                with contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(ingest.main(args + ["--request-budget", "4"]), 1)
                request.assert_not_called()
                self.assertEqual(ingest.main(args), 0)
            results = json.loads(output.getvalue())
            self.assertEqual(request.call_count, len(feeds))
            self.assertEqual([r["source_id"] for r in results], [s["id"] for s in feeds])
            for result in results:
                self.assertTrue(result["coverage"]["baseline"])
                self.assertEqual(result["coverage"]["new_video_ids"], [])

    def test_watch_rejects_more_than_thirty_feeds_before_fetch(self):
        sources = [atom(channel=f"UC{i:022}", id=f"yt-{i}") for i in range(31)]
        with patch.object(ingest, "load_sources", return_value=sources), \
                patch("urllib.request.OpenerDirector.open") as request, \
                contextlib.redirect_stderr(io.StringIO()) as error:
            self.assertEqual(ingest.main(["--watch-youtube"]), 1)
            self.assertIn("budget", error.getvalue())
            request.assert_not_called()

    def test_watch_only_polls_enabled_atom_sources_and_stops_on_rate_limit(self):
        sources = [source("x"), atom(id="yt-one"), source(), atom(id="yt-off", enabled=False),
                   atom(channel="UC" + "b" * 22, id="yt-two"), atom(channel="UC" + "c" * 22, id="yt-three")]
        with tempfile.TemporaryDirectory(dir=ingest.ROOT / "data") as directory:
            root = Path(directory)
            ingest.save_json(root / "config.json", {"version": 1, "sources": sources})
            args = ["--config", str(root / "config.json"), "--data-dir", str(root / "cache"), "--watch-youtube"]
            responses = [io.BytesIO(feed([("a", 1)])),
                         urllib.error.HTTPError("hidden", 429, "secret", {}, io.BytesIO(b"secret"))]
            with patch.object(ingest, "load_env", side_effect=AssertionError("No credentials")), \
                    patch("urllib.request.OpenerDirector.open", side_effect=responses) as request, \
                    patch.object(ingest.time, "sleep"), contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(ingest.main(args), 1)
            results = json.loads(output.getvalue())
            self.assertEqual(request.call_count, 2)
            self.assertEqual([item["status"] for item in results], ["success", "failed", "skipped"])
            self.assertEqual({p.name for p in (root / "cache").iterdir()}, {"yt-one", "yt-two"})
            self.assertNotIn("secret", output.getvalue())
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(ingest.main(args + ["--request-budget", "1"]), 1)
                self.assertEqual(ingest.main(args + ["--source", "test-x"]), 1)
                self.assertEqual(ingest.main(args + ["--allow-paid-x"]), 1)

    def test_enabled_and_credentials_gates(self):
        with self.assertRaisesRegex(ingest.IngestError, "disabled"):
            ingest.gate(source(enabled=False), credentials("youtube"))
        with self.assertRaisesRegex(ingest.IngestError, "credentials"):
            ingest.gate(source(), {})
        self.assertEqual(ingest.gate(source(), credentials("youtube")), "Example")

    def test_x_requires_paid_opt_in(self):
        with self.assertRaisesRegex(ingest.IngestError, "allow-paid-x"):
            ingest.gate(source("x"), credentials("x"))
        ingest.gate(source("x"), credentials("x"), allow_paid_x=True)

    def test_reddit_approval_is_not_implied_by_credentials(self):
        with self.assertRaisesRegex(ingest.IngestError, "approval"):
            ingest.gate(source("reddit"), credentials("reddit"))
        self.assertEqual(ingest.gate(source("reddit", access_approved=True), credentials("reddit")), "bigfoot")

    def test_default_plan_no_network_no_data_writes(self):
        with tempfile.TemporaryDirectory(dir=ingest.ROOT / "data") as directory:
            root = Path(directory)
            config = root / "config.json"
            ingest.save_json(config, {"version": 1, "sources": [source()]})
            with patch.object(ingest.Client, "request", side_effect=AssertionError("Network forbidden")):
                with contextlib.redirect_stdout(io.StringIO()) as output:
                    code = ingest.main(["--config", str(config), "--data-dir", str(root / "cache")])
            self.assertEqual(code, 0)
            self.assertIn("plan_only_no_network_no_writes", output.getvalue())
            self.assertFalse((root / "cache").exists())

    def test_stable_id_upsert_and_removal(self):
        existing = {"1": {"id": "1", "title": "old"}, "2": {"id": "2"}}
        merged = ingest.upsert(existing, [{"id": "1", "title": "new"}, {"id": "1", "title": "newest"}], {"2"}, NOW, 24)
        self.assertEqual(list(merged), ["1"])
        self.assertEqual(merged["1"]["title"], "newest")
        self.assertEqual(merged["1"]["expires_at"], ingest.stamp(NOW + timedelta(hours=24)))

    def test_retention_purge_and_24_hour_ceiling(self):
        rows = [
            {"id": "expired", "fetched_at": ingest.stamp(NOW - timedelta(hours=25)), "expires_at": ingest.stamp(NOW + timedelta(days=99))},
            {"id": "invalid", "fetched_at": "bad", "expires_at": "bad"},
            {"id": "current", "fetched_at": ingest.stamp(NOW - timedelta(hours=1)), "expires_at": ingest.stamp(NOW + timedelta(hours=2))},
        ]
        with tempfile.TemporaryDirectory(dir=ingest.ROOT / "data") as directory:
            root = Path(directory)
            path = root / "test-youtube" / "records.json"
            ingest.save_json(path, rows)
            remaining, count = ingest.purge(source(), root, NOW)
            self.assertEqual(count, 2)
            self.assertEqual(list(remaining), ["current"])
            self.assertEqual(len(json.loads(path.read_text())), 1)

    def test_youtube_metadata_only_and_capped_pagination(self):
        client = FixtureClient([
            {"items": [{"id": "UC" + "1" * 22, "contentDetails": {"relatedPlaylists": {"uploads": "UU123"}}}]},
            {"items": [{"snippet": {"title": "Interview", "description": "Public summary"},
                         "contentDetails": {"videoId": "video1", "videoPublishedAt": "2026-10-07T00:00:00Z"}}],
             "nextPageToken": "more"},
        ])
        rows, deleted, scan = ingest.scan(source(), credentials("youtube"), client, 1, 50, {})
        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0]["encounter_date"])
        self.assertEqual(rows[0]["published_at"], "2026-10-07T00:00:00Z")
        self.assertEqual(client.calls, 2)
        self.assertTrue(scan["scan_capped"])
        self.assertFalse(scan["archive_complete"])
        self.assertFalse(scan["continuation_saved"])
        self.assertTrue(all("captions" not in url for url, _ in client.requests))
        coverage = ingest.coverage_summary(scan, "prior1")
        self.assertTrue(coverage["possible_gap"])
        self.assertNotIn("observed_ids", coverage)

    def test_contiguous_recent_scan_is_still_not_complete_archive(self):
        scan = {"observed_ids": ["new", "old"], "archive_complete": False, "scan_capped": False}
        result = ingest.coverage_summary(scan, "old")
        self.assertFalse(result["possible_gap"])
        self.assertFalse(result["archive_complete"])
        self.assertTrue(result["previous_newest_seen"])

    def test_x_never_requests_a_page_over_remaining_paid_item_cap(self):
        client = FixtureClient([])
        with self.assertRaisesRegex(ingest.IngestError, "at least 5"):
            ingest.scan(source("x"), credentials("x"), client, 2, 4, {})
        self.assertEqual(client.calls, 0)
        client = FixtureClient([
            {"data": {"id": "123"}},
            {"data": [{"id": str(number), "text": "Report"} for number in range(8)], "meta": {"next_token": "next"}},
        ])
        rows, _, result = ingest.scan(source("x"), credentials("x"), client, 2, 12, {})
        self.assertEqual(client.calls, 2)
        self.assertEqual(len(rows), 8)
        self.assertEqual(client.requests[1][1]["max_results"], 12)
        self.assertTrue(result["scan_capped"])
        self.assertTrue(result["pagination_remaining"])

    def test_youtube_pinned_channel_identity(self):
        pinned = "UC" + "1" * 22
        client = FixtureClient([{"items": [{"id": "wrong-channel", "contentDetails": {"relatedPlaylists": {"uploads": "UU123"}}}]}])
        with self.assertRaisesRegex(ingest.IngestError, "identity"):
            ingest.scan(source(channel_id=pinned), credentials("youtube"), client, 1, 50, {})
        self.assertEqual(client.calls, 1)
        self.assertEqual(client.requests[0][1]["id"], pinned)
        self.assertNotIn("forHandle", client.requests[0][1])

    def test_http_200_error_payload_is_not_success(self):
        client = ingest.Client()
        with patch("urllib.request.OpenerDirector.open", return_value=io.BytesIO(b'{"errors":[{"message":"secret-value"}]}')):
            with self.assertRaises(ingest.IngestError) as caught:
                client.request("https://api.test/")
        self.assertNotIn("secret-value", str(caught.exception))
        self.assertIn("API reported an error", str(caught.exception))

    def test_nonfinite_cli_limits_rejected(self):
        for flag, value in (("--interval", "nan"), ("--interval", "inf"), ("--retention-hours", "nan")):
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(ingest.main([flag, value]), 1)

    def test_successful_x_run_replaces_previous_window(self):
        with tempfile.TemporaryDirectory(dir=ingest.ROOT / "data") as directory:
            args = ingest.parser().parse_args([])
            args.data_dir = Path(directory)
            args.max_items, args.allow_paid_x = 10, True
            folder = args.data_dir / "test-x"
            ingest.save_json(folder / "records.json", [{"id": "old", "text": "no longer verified", "fetched_at": ingest.stamp(NOW), "expires_at": ingest.stamp(NOW + timedelta(hours=24))}])
            client = FixtureClient([{"data": {"id": "123"}}, {"data": [{"id": "new", "text": "Current report"}], "meta": {"result_count": 1}}])
            result = ingest.run_source(source("x"), args, credentials("x"), client, NOW)
            cached = json.loads((folder / "records.json").read_text())
            self.assertEqual([row["id"] for row in cached], ["new"])
            self.assertEqual(result["coverage"]["cache_mode"], "replace_with_current_window")
            self.assertEqual(result["resolved_identity"]["account_id"], "123")
            state = json.loads((folder / "state.json").read_text())
            self.assertEqual(state["resolved_identity"], result["resolved_identity"])

    def test_identity_is_pinned_after_success_and_later_mismatch_fails(self):
        with tempfile.TemporaryDirectory(dir=ingest.ROOT / "data") as directory:
            args = ingest.parser().parse_args([])
            args.data_dir = Path(directory)
            args.max_items, args.allow_paid_x = 10, True
            first = FixtureClient([{"data": {"id": "123"}}, {"data": [], "meta": {"result_count": 0}}])
            ingest.run_source(source("x"), args, credentials("x"), first, NOW)
            second = FixtureClient([{"data": {"id": "456"}}])
            with self.assertRaisesRegex(ingest.IngestError, "identity changed"):
                ingest.run_source(source("x"), args, credentials("x"), second, NOW + timedelta(hours=1))
            state = ingest.load_json(args.data_dir / "test-x" / "state.json", {})
            self.assertEqual(state["resolved_identity"]["account_id"], "123")
            self.assertEqual(state["last_success_at"], ingest.stamp(NOW))
            self.assertEqual(second.calls, 1)

    def test_changed_handle_needs_explicit_new_source_or_state_reset(self):
        prior = {"platform": "x", "account_id": "123", "configured_handle": "example"}
        client = FixtureClient([])
        with self.assertRaisesRegex(ingest.IngestError, "handle changed"):
            ingest.scan(source("x", handle="Changed"), credentials("x"), client, 1, 10, {}, prior)
        self.assertEqual(client.calls, 0)

    def test_x_config_user_id_is_enforced(self):
        client = FixtureClient([{"data": {"id": "456"}}])
        with self.assertRaisesRegex(ingest.IngestError, "configured user ID"):
            ingest.scan(source("x", user_id="123"), credentials("x"), client, 1, 10, {})
        self.assertEqual(client.calls, 1)

    def test_youtube_handle_resolution_is_pinned(self):
        prior = {"platform": "youtube", "account_id": "UC" + "1" * 22, "configured_handle": "example"}
        client = FixtureClient([{"items": [{"id": "UC" + "2" * 22, "contentDetails": {"relatedPlaylists": {"uploads": "UU123"}}}]}])
        with self.assertRaisesRegex(ingest.IngestError, "identity changed"):
            ingest.scan(source(), credentials("youtube"), client, 1, 50, {}, prior)
        self.assertEqual(client.calls, 1)

    def test_purge_sweeps_orphaned_direct_cache_folders_only(self):
        expired = {"id": "old", "fetched_at": ingest.stamp(NOW - timedelta(hours=25)), "expires_at": ingest.stamp(NOW - timedelta(hours=1))}
        with tempfile.TemporaryDirectory(dir=ingest.ROOT / "data") as directory:
            root = Path(directory)
            orphan = root / "removed-source"
            ingest.save_json(orphan / "records.json", [expired])
            (orphan / "records.json.tmp").write_text("interrupted content")
            (orphan / "keep.txt").write_text("unrelated")
            ingest.save_json(orphan / "nested" / "records.json", [expired])
            result = ingest.purge_all([source()], root, NOW)
            item = next(item for item in result if item["source_id"] == "removed-source")
            self.assertTrue(item["orphaned"])
            self.assertEqual(item["purged_items"], 1)
            self.assertEqual(ingest.load_json(orphan / "records.json", None), [])
            self.assertFalse((orphan / "records.json.tmp").exists())
            self.assertEqual((orphan / "keep.txt").read_text(), "unrelated")
            self.assertEqual(len(ingest.load_json(orphan / "nested" / "records.json", [])), 1)
            self.assertTrue(orphan.exists())

    def test_purge_skips_reparse_folder_without_touching_contents(self):
        with tempfile.TemporaryDirectory(dir=ingest.ROOT / "data") as directory:
            root = Path(directory)
            linked = root / "linked-source"
            ingest.save_json(linked / "records.json", [{"id": "must-not-touch"}])
            original_check = ingest.is_link_or_reparse
            with patch.object(ingest, "is_link_or_reparse", side_effect=lambda path: path == linked or original_check(path)):
                result = ingest.purge_all([], root, NOW)
            self.assertEqual(result[0]["status"], "skipped")
            self.assertEqual(ingest.load_json(linked / "records.json", [])[0]["id"], "must-not-touch")

    def test_purge_only_can_target_orphan_absent_from_config(self):
        with tempfile.TemporaryDirectory(dir=ingest.ROOT / "data") as directory:
            root = Path(directory)
            config = root / "config.json"
            ingest.save_json(config, {"version": 1, "sources": []})
            cache = root / "cache"
            ingest.save_json(cache / "old-source" / "records.json", [{"id": "expired"}])
            with contextlib.redirect_stdout(io.StringIO()) as output:
                code = ingest.main(["--config", str(config), "--data-dir", str(cache), "--purge-only", "--source", "old-source"])
            self.assertEqual(code, 0)
            self.assertTrue(json.loads(output.getvalue())[0]["orphaned"])

    def test_reddit_revalidates_cache_and_discards_deleted_content(self):
        client = FixtureClient([
            {"access_token": "ephemeral-secret"},
            {"data": {"children": []}},
            {"data": {"children": [
                {"kind": "t3", "data": {"id": "new", "name": "t3_new", "title": "Encounter", "selftext": "Witness account", "created_utc": 1791374400, "permalink": "/r/bigfoot/comments/new/", "author": "do-not-store-me"}},
                {"kind": "t3", "data": {"id": "gone", "name": "t3_gone", "selftext": "[removed]"}},
            ], "after": None}},
        ])
        rows, deleted, scan = ingest.scan(source("reddit"), credentials("reddit"), client, 1, 50, {"t3_old": {"id": "t3_old"}})
        self.assertEqual(deleted, {"t3_old", "t3_gone"})
        self.assertTrue(scan["cached_ids_revalidated"])
        self.assertEqual(len(rows), 1)
        self.assertNotIn("author", rows[0])
        self.assertIn("/api/info", client.requests[1][0])
        self.assertIsNone(rows[0]["encounter_date"])

    def test_http_failure_never_leaks_url_token_or_body(self):
        error = urllib.error.HTTPError("https://api.test/?key=secret-value", 429, "secret-value",
            {"Retry-After": "120", "x-rate-limit-reset": "secret-value"}, io.BytesIO(b"secret-value"))
        client = ingest.Client()
        with patch("urllib.request.OpenerDirector.open", side_effect=error):
            with self.assertRaises(ingest.IngestError) as caught:
                client.request("https://api.test/", {"key": "secret-value"})
        self.assertNotIn("secret-value", str(caught.exception))
        self.assertNotIn("https://", str(caught.exception))
        self.assertIn("120 seconds", str(caught.exception))
        self.assertEqual(client.calls, 1)

    def test_request_budget_is_hard_stop(self):
        self.assertEqual(ingest.Client(ingest.parser().parse_args([]).request_budget).budget, 4)
        client = ingest.Client(budget=0)
        with patch("urllib.request.OpenerDirector.open", side_effect=AssertionError("Network forbidden")):
            with self.assertRaisesRegex(ingest.IngestError, "budget"):
                client.request("https://api.test/")
        self.assertEqual(client.calls, 0)

    def test_failed_run_preserves_success_time_but_clears_social_cache(self):
        with tempfile.TemporaryDirectory(dir=ingest.ROOT / "data") as directory:
            args = ingest.parser().parse_args([])
            args.data_dir = Path(directory)
            args.max_items = 10
            args.allow_paid_x = True
            folder = args.data_dir / "test-x"
            ingest.save_json(folder / "state.json", {"last_success_at": "2026-10-07T00:00:00Z"})
            ingest.save_json(folder / "records.json", [{"id": "old", "text": "cached", "fetched_at": ingest.stamp(NOW), "expires_at": ingest.stamp(NOW + timedelta(hours=24))}])
            client = FixtureClient([RuntimeError("secret-value response body")])
            with self.assertRaises(ingest.IngestError):
                ingest.run_source(source("x"), args, credentials("x"), client, NOW)
            state = json.loads((folder / "state.json").read_text())
            self.assertEqual(state["last_success_at"], "2026-10-07T00:00:00Z")
            self.assertEqual(state["last_attempt_at"], ingest.stamp(NOW))
            self.assertEqual(state["status"], "failed")
            self.assertNotIn("secret-value", json.dumps(state))
            self.assertEqual(json.loads((folder / "records.json").read_text()), [])

    def test_source_path_traversal_rejected(self):
        with tempfile.TemporaryDirectory(dir=ingest.ROOT / "data") as directory:
            config = Path(directory) / "sources.json"
            ingest.save_json(config, {"version": 1, "sources": [source(id="../outside")]})
            with self.assertRaisesRegex(ingest.IngestError, "source ID"):
                ingest.load_sources(config)


if __name__ == "__main__":
    unittest.main()
