"""Offline tests for candidate triage and feed freshness."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

import ingest_sources as feeds
import vocal_watch as watch


NOW = datetime(2026, 12, 21, 12, tzinfo=timezone.utc)
CID = "UC" + "a" * 22
SOURCE = dict(id="audio", enabled=True, handle="example", platform="youtube", transport="atom", channel_id=CID)


def atom(items, cid=CID):
    xml = f'<feed xmlns="{feeds.ATOM[1:-1]}" xmlns:yt="{feeds.YT[1:-1]}"><yt:channelId>{cid}</yt:channelId>'
    for key, title in items:
        xml += (f"<entry><yt:channelId>{cid}</yt:channelId><yt:videoId>{key * 11}</yt:videoId>"
                f"<title>{title}</title><published>2026-12-20T12:00:00Z</published></entry>")
    return (xml + "</feed>").encode()


class VocalWatchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)

    def run_live(self, items, **options):
        client = Mock(throttled=False)
        client.request.return_value = atom(items)
        report = watch.watch([SOURCE], self.data, NOW, client, **options)
        self.assertEqual(client.request.call_count, 1)
        self.assertEqual(client.request.call_args.args[:2], (feeds.YOUTUBE_FEED, {"channel_id": CID}))
        return report

    def test_cues_are_only_hypotheses(self):
        for title, category in [
            ("Recorded Samurai chatter", "speech_recording"),
            ("Mumbling in the trees, no recording", "speech_report"),
            ("Sierra Sounds", "check_reuse"),
            ("Chatter on tape after playback", "check_reuse"),
            ("Voices heard " + "x" * 130 + " audio podcast", "speech_report"),
            ("New raw audio of whoops", "call_recording"),
            ("Growls in a story", "call_report"),
            ("Recorded vocalizations", "unspecified_recording"),
        ]:
            with self.subTest(title=title):
                self.assertEqual(watch.classify({"title": title})[0], category)
        self.assertIsNone(watch.classify({"title": "Yellowstone tracks and yellow eyes https://a.com/chatter"}))

    def test_archive_is_a_lead_and_derivatives_stay_separate(self):
        for title, expected in [
            ("Unreleased Sierra Sounds", "archive_lead"),
            ("Two independent recorders caught whispers", "archive_lead"),
            ("First-generation cassette of chatter", "archive_lead"),
            ("No recording of whispers on the second recorder", "speech_report"),
            ("Playback on two recorders, voices and whistles", "check_reuse"),
            ("Reupload of original tape, voices in the dark", "check_reuse"),
            ("Chatter " + "x"*180 + " master tape", "speech_report"),
            ("Voices but couldn’t capture audio", "speech_report"),
        ]:
            with self.subTest(title=title):
                self.assertEqual(watch.classify({"title":title})[0],expected)
        self.assertIsNone(watch.classify({"title":"Two microphones at a busy junction"}))

    def test_language_variants_and_negation(self):
        for title in ("Grabación de voces en el bosque", "Enregistrement de voix",
                      "Gravação de sussurros", "Запись разговора в лесу",
                      "Rekaman percakapan dari hutan", "野人说话声录音", "山の話し声を録音"):
            with self.subTest(title=title):
                self.assertEqual(watch.classify({"title":title})[0],"speech_recording")
        for title in ("Voces sin grabación", "Voix sans enregistrement", "Нет записи разговора",
                      "Percakapan tanpa rekaman", "山の話し声、録音なし", "说话声没有录音"):
            with self.subTest(title=title):
                self.assertEqual(watch.classify({"title":title})[0],"speech_report")
        self.assertEqual(watch.classify({"title":"录音 模仿说话声"})[0],"check_reuse")
        self.assertIsNone(watch.classify({"title":"Forest https://example.net/说话声录音"}))

    def test_expired_and_wrong_identity_are_never_used(self):
        folder = self.data / "ingest/audio"
        rows = feeds.read_feed(atom([("a", "Woods chatter recorded")]), CID)
        feeds.save_json(folder / "records.json", list(feeds.upsert({}, rows, [], NOW, 24).values()))
        state = dict(status="success", coverage={"scan_capped": False}, cache_count=1, resolved_identity={"account_id": CID})
        feeds.save_json(folder / "state.json", state)
        self.assertEqual(len(watch.watch([SOURCE], self.data, NOW)["candidates"]), 1)
        expired = watch.watch([SOURCE], self.data, NOW + timedelta(hours=24))
        self.assertEqual(expired["feeds"][0]["status"], "failed")
        self.assertFalse(expired["candidates"])
        self.assertFalse(watch.watch([{**SOURCE, "channel_id": CID.upper()}], self.data, NOW)["candidates"])

    def test_baseline_dedup_and_category_update(self):
        items = [("a", "Woods chatter"), ("a", "Woods chatter"), ("b", "Tracks")]
        baseline = self.run_live(items)
        self.assertEqual([r["status"] for r in baseline["candidates"]], ["baseline"])
        self.assertFalse(self.run_live(items, new_only=True)["candidates"])
        changed = self.run_live([("c", "Howl"), ("a", "Woods chatter recorded")], new_only=True)
        self.assertEqual([r["status"] for r in changed["candidates"]], ["changed", "new"])
        self.assertFalse(changed["feeds"][0]["possible_gap"])
        self.assertTrue(self.run_live(items)["feeds"][0]["possible_gap"])
        raw = (self.data / "analysis/vocal-watch/state.json").read_text(encoding="utf8")
        for value in ("Woods", "chatter", "https://", "b" * 11):
            self.assertNotIn(value, raw)

    def test_failure_keeps_good_results_and_throttling_stops_requests(self):
        client = Mock(throttled=False)
        client.request.side_effect = [feeds.IngestError("Unavailable"), atom([("d", "Scream")], CID.upper())]
        selected = [SOURCE, {**SOURCE, "id": "second", "channel_id": CID.upper()}]
        report = watch.watch(selected, self.data, NOW, client)
        self.assertEqual([r["status"] for r in report["feeds"]], ["failed", "ok"])
        self.assertEqual(len(report["candidates"]), 1)
        client.throttled = True
        report = watch.watch(selected, self.data, NOW, client)
        self.assertFalse(report["candidates"])
        self.assertEqual(client.request.call_count, 2)

    def test_feed_ids_pinned_before_network_access(self):
        chosen = watch.sources(True, [CID, CID])
        ids = [s.get("channel_id") for s in chosen]
        self.assertEqual(ids.count(CID), 1)
        for channel in watch.CHANNELS.values():
            self.assertIn(channel, ids)
        with self.assertRaises(feeds.IngestError):
            watch.sources(True, ["https://example.org/"])


if __name__ == "__main__":
    unittest.main()
