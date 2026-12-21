"""Triage recent publisher metadata. No media, captions, credentials or outreach.

python scripts/vocal_watch.py                      # inspect existing fresh feed caches
python scripts/vocal_watch.py --poll                # poll enabled Atom feeds + audio channels
python scripts/vocal_watch.py --poll --new-only     # omit baselines and unchanged leads
Repeat --channel UC... with --poll to include more verified YouTube channels.
Results are an expiring review window, never a claim that audio exists or is authentic.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import timedelta
from itertools import islice

import ingest_sources as feeds


CHANNELS = {"thinkerthunker": "UCO1tABYyf7OHwv5hNIyckzQ", "whoop_project": "UC_2IwGWNLONpSnRWOrQXteg",
            "nawac": "UCGZiUIEUhkFPyuGdDWx1WcQ"}
SPEECH = re.compile(r"\b(?:samurai|chatter(?:ing)?|speech|gibberish|(?:babbl|mumbl)(?:es?|ed|ing)|"
                    r"(?:jabber|mutter|murmur)(?:s|ing|ed)?|talking backwards|language|voices?|speaking|"
                    r"(?:talking|conversing) (?:bigfoot|sasquatch)|(?:bigfoot|sasquatch) (?:talking|conversation)|"
                    r"rapid[ -]fire (?:sequence|vocal\w*|talk))\b")
CALL = re.compile(r"\b(?:(?:howl|scream|yell|yelp|whoop|roar|growl|holler|shriek)(?:s|ing|ed)?|whistl(?:es?|ed|ing))\b")
VOCAL = re.compile(r"\b(?:vocals?|vocali[sz]ations?)\b")
MEDIA = re.compile(r"\b(?:audio|recordings?|recorded|taped|caught on tape|sound clips?|wav|mp3)\b")
NEGATIVE = re.compile(r"\b(?:(?:no|without|never|failed to|couldn['â€™]t|not) (?:any )?(?:audio|record\w*|capture\w*)"
                      r"|(?:captured|recorded) nothing|(?:wasn['â€™]t|not) recorded)\b")
REUSE = re.compile(r"\b(?:sierra (?:sounds?|recordings?|tapes?)|ron morehead|alan berry|play[ -]?back|"
                   r"broadcast(?:ing)? calls?|replay\w*|repost\w*|compilation|re-?enact\w*|imitations?)\b")
ORDER = ("speech_recording", "speech_report", "check_reuse", "call_recording", "unspecified_recording", "call_report")


def classify(row):
    """Look for nearby recording cues. Do not promote a distant plug for an audiobook."""
    text = re.sub(r"https?://\S+", " ", (row["title"] + "\n" + row.get("description", "")).casefold())
    sound = SPEECH.search(text) or CALL.search(text) or VOCAL.search(text)
    reuse = sorted(set(REUSE.findall(text)))
    if not sound and not any(term.startswith("sierra ") for term in reuse):
        return None
    if reuse:
        return "check_reuse", ([sound[0]] if sound else []) + reuse
    for kind, pattern in (("speech", SPEECH), ("call", CALL), ("unspecified", VOCAL)):
        for cue in pattern.finditer(text):
            nearby = text[max(0, cue.start() - 110):cue.end() + 110]
            recording = MEDIA.search(nearby)
            if recording and not NEGATIVE.search(nearby):
                return kind + "_recording", [cue[0], recording[0]]
        if kind == "speech" and SPEECH.search(text):
            return "speech_report", [sound[0]]
    if CALL.search(text):
        return "call_report", [sound[0]]
    return None


def sources(poll, channels):
    enabled = [s for s in feeds.load_sources(feeds.ROOT / "config/source-streams.json")
               if feeds.is_feed(s) and s.get("enabled") is True]
    if poll:
        added = list(CHANNELS.items()) + [(f"custom_{digest(c)}", c) for c in channels]
        for name, cid in added:
            if any(s.get("channel_id") == cid for s in enabled):
                continue
            enabled.append(dict(id=f"youtube_{name}", platform="youtube", transport="atom",
                                channel_id=cid, enabled=True, handle=name))
    if not 1 <= len(enabled) <= 12:
        raise feeds.IngestError("Select between 1 and 12 public feeds.")
    for source in enabled:
        feeds.gate(source, {})
    return enabled


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()[:24]


def cached(source, data, now):
    folder = feeds.confined_cache_folder(data / "ingest", source["id"])
    state = feeds.load_json(folder / "state.json", {})
    identity = source.get("channel_id") or source["blog_id"]
    if state.get("status") != "success" or state.get("resolved_identity", {}).get("account_id") != identity:
        raise feeds.IngestError("Missing, failed or mismatched cache. Refresh the feed.")
    rows = feeds.load_json(folder / "records.json", [])
    fresh = feeds.fresh_records(rows, now)
    if len(fresh) != len(rows) or len(fresh) != state["cache_count"] or not fresh:
        raise feeds.IngestError("Empty, incomplete or expired cache. Refresh the feed.")
    return list(fresh.values()), state["coverage"]


def watch(selected, data, now, client=None, new_only=False):
    # Preserve only a short cursor of opaque IDs and classification fingerprints.
    path = feeds.confined_cache_folder(data / "analysis", "vocal-watch") / "state.json"
    state = feeds.load_json(path, {})
    summary, matches = [], {}
    for source in selected:
        sid = source["id"]
        identity = source.get("channel_id") or source["blog_id"]
        previous = state.get(identity, {})
        try:
            if client is None:
                rows, coverage = cached(source, data, now)
            else:
                if client.throttled:
                    raise feeds.IngestError("Skipped after rate limit.")
                rows, _, coverage = feeds.scan(source, {}, client, 1, 50, {})
                if not rows:
                    raise feeds.IngestError("Empty feed. Check publisher manually.")
            cursor, pending = {}, {}
            for row in rows:
                uid = digest(row["platform"] + ":" + row["id"])
                match = classify(row)
                cursor[uid] = digest(str(match))
                if not match or uid in matches:
                    continue
                status = ("baseline" if not previous else "new" if uid not in previous else
                          "changed" if previous[uid] != cursor[uid] else "seen")
                if not new_only or status in ("new", "changed"):
                    category, cues = match
                    pending[uid] = dict(source=sid, status=status, category=category, cues=cues,
                                        title=row["title"], url=row["url"], published_at=row["published_at"],
                                        expires_at=row.get("expires_at") or feeds.stamp(now + timedelta(hours=24)))
            gap = bool(coverage.get("possible_gap") or (previous and next(iter(previous)) not in cursor))
            summary.append(dict(source=sid, status="ok", items=len(rows), baseline=not previous,
                                possible_gap=gap, capped=coverage["scan_capped"], newest=rows[0]["published_at"]))
            cursor.update((k, v) for k, v in previous.items() if k not in cursor)
            state[identity] = dict(islice(cursor.items(), 100))
            matches.update(pending)
        except (feeds.IngestError, OSError, TypeError, ValueError, KeyError, AttributeError) as exc:
            message = str(exc) if isinstance(exc, feeds.IngestError) else "Invalid feed or local cache."
            summary.append(dict(source=sid, status="failed", message=message))
    feeds.save_json(path, state)
    return dict(mode="live" if client else "cache", checked_at=feeds.stamp(now), feeds=summary,
                candidates=sorted(matches.values(), key=lambda m: ORDER.index(m["category"])))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--poll", action="store_true", help="Read public metadata once, at most 12 requests.")
    parser.add_argument("--channel", action="append", default=[], help="Additional pinned YouTube channel ID.")
    parser.add_argument("--new-only", action="store_true", help="Only new or changed matches after baseline.")
    args = parser.parse_args(argv)
    if args.channel and not args.poll:
        parser.error("--channel requires --poll")
    try:
        chosen = sources(args.poll, args.channel)
        client = feeds.Client(budget=len(chosen)) if args.poll else None
        report = watch(chosen, feeds.ROOT / "data", feeds.utcnow(), client, args.new_only)
    except (feeds.IngestError, OSError, AttributeError, TypeError, ValueError, KeyError):
        print("Check channel IDs, configuration and local cursor storage.", file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2))
    return int(any(result["status"] != "ok" for result in report["feeds"]))


if __name__ == "__main__":
    raise SystemExit(main())
