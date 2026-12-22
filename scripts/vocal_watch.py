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
import unicodedata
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
ORDER = ("speech_recording", "archive_lead", "speech_report", "check_reuse", "call_recording",
         "unspecified_recording", "call_report")

# Metadata heuristics only. Anonymous accounts, derivatives and denials must
# not be treated as independent recordings. These lists are not exhaustive.
EXTRA_SPEECH = re.compile(
    r"\b(?:whispers?|whispering|talk[- ]like|conversation[- ]like|chattering|"
    r"conversaci[oó]n|voces|susurros?|balbuceos?|habla|conversa|sussurros?|vozes|"
    r"bavardage|voix|chuchotements?|murmures?|paroles|"
    r"бормотани[ея]|разговор[а-я]*|голос(?:а|ов)?|речь|ш[её]пот|"
    r"percakapan|bisikan|berbicara)\b|说话声|說話聲|对话声|對話聲|喃喃自语|話し声|ささやき声")
EXTRA_MEDIA = re.compile(
    r"\b(?:grabaci[oó]n|grabaciones|grabad[ao]s?|gravaç(?:ão|ões)|gravado|enregistr(?:é[es]*|ements?)|"
    r"аудиозапис[а-яь]*|запис(?:ь|и|ал[аи]?|ано)|рекордер|rekaman|direkam)\b|录音|錄音|録音")
EXTRA_NO = re.compile(
    r"\b(?:(?:no|never|did not|didn['’]t|couldn['’]t|wasn['’]t|cannot|unable to)\s+"
    r"(?:(?:get|capture|find|make|have)\s+)?(?:a |any |the )?(?:record\w*|capture\w*|audio|tape\w*)|"
    r"recording failed|recorder (?:was off|failed)|sin (?:audio|grabaci[oó]n)|no (?:se )?grab\w*|"
    r"sem (?:áudio|gravação)|sans (?:audio|enregistrement)|pas d['’]enregistrement|"
    r"нет записи|не запис\w*|tanpa rekaman|tidak direkam)\b|没有录音|沒有錄音|録音なし")
ARCHIVE = re.compile(
    r"\b(?:(?:unreleased|unpublished|un(?:cut|edited)|original|master|first[- ]generation|"
    r"previously unheard|never[- ]before[- ]heard) (?:field |sierra |bigfoot |sasquatch )?"
    r"(?:tapes?|recordings?|reels?|cassettes?|audio|sounds?)|"
    r"(?:two|both|second|multiple|separate) (?:independent )?(?:recorders?|microphones?)|"
    r"cinta original|bande originale|оригинал записи)\b|原始录音|原始錄音|原音テープ")
DERIVATIVE = re.compile(r"\b(?:reupload|recopilaci[oó]n|imitaci[oó]n|montage|imitateur|"
                        r"перезалив|имитация|компиляция|kompilasi)\b|模仿|转载|轉載")


def nearby(text, cue):
    return text[max(0,cue.start()-110):cue.end()+110]


def denied(snippet):
    return NEGATIVE.search(snippet) or EXTRA_NO.search(snippet)


def classify(row):
    """Look for nearby recording cues. Do not promote a distant plug for an audiobook."""
    text = unicodedata.normalize("NFKC", row["title"] + "\n" + row.get("description", "")).casefold()
    text = re.sub(r"\s+", " ", re.sub(r"https?://\S+", " ", text))
    speech = SPEECH.search(text) or EXTRA_SPEECH.search(text)
    sound = speech or CALL.search(text) or VOCAL.search(text)
    reuse = sorted(set(REUSE.findall(text)+DERIVATIVE.findall(text)))
    sierra = any(term.startswith("sierra ") for term in reuse)
    if not sound and not sierra:
        return None
    archive = ARCHIVE.search(text)
    window = nearby(text,archive) if archive else ""
    if archive and (SPEECH.search(window) or EXTRA_SPEECH.search(window)
                    or sierra and "sierra " in window) and not denied(window):
        if not (DERIVATIVE.search(text) or any(x.startswith(("replay","repost","compilation",
                "imitation","playback","play back","play-back","re-enact","reenact")) for x in reuse)):
            return "archive_lead", ([sound[0]] if sound else []) + [archive[0]] + reuse
    if reuse:
        return "check_reuse", ([sound[0]] if sound else []) + reuse
    for kind, patterns in (("speech", (SPEECH, EXTRA_SPEECH)), ("call", (CALL,)), ("unspecified", (VOCAL,))):
        for pattern in patterns:
            for cue in pattern.finditer(text):
                snippet = nearby(text, cue)
                recording = MEDIA.search(snippet) or EXTRA_MEDIA.search(snippet)
                if recording and not denied(snippet):
                    return kind + "_recording", [cue[0], recording[0]]
        if kind == "speech" and speech:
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
