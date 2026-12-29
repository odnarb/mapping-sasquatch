"""Bounded, opt-in feed and API discovery. No complete archive or encounter extraction.

Default invocation only prints a plan. Credentials stay outside the frontend.
Each source has a separate, expiring cache. Run --purge-only hourly if enabled.
"""
from __future__ import annotations

import argparse
import base64
from datetime import datetime, timedelta, timezone
import json
import math
import os
from pathlib import Path
import re
import stat
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
SAFE_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{0,79}$")
HANDLE = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")
CHANNEL = re.compile(r"UC[A-Za-z0-9_-]{22}")
YOUTUBE_FEED = "https://www.youtube.com/feeds/videos.xml"
RMSO_FEED = "https://rmsobigfoot.blogspot.com/feeds/posts/default"
RMSO_BLOG = "5674484373741200236"
ATOM = "{http://www.w3.org/2005/Atom}"
YT = "{http://www.youtube.com/xml/schemas/2015}"
MEDIA = "{http://search.yahoo.com/mrss/}"
CREDENTIALS = {
    "youtube": ("YOUTUBE_API_KEY",),
    "x": ("X_BEARER_TOKEN",),
    "reddit": ("REDDIT_CLIENT_ID", "REDDIT_CLIENT_SECRET", "REDDIT_REFRESH_TOKEN", "REDDIT_USER_AGENT"),
}


class IngestError(Exception):
    """Only fixed, non-sensitive messages may be constructed as IngestErrors."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, new_url):
        # Do not forward bearer credentials or API-key queries to another host.
        return None


def utcnow():
    return datetime.now(timezone.utc)


def stamp(value):
    return value.isoformat().replace("+00:00", "Z")


def parse_stamp(value):
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
    except (AttributeError, ValueError, TypeError):
        return datetime.min.replace(tzinfo=timezone.utc)


def load_env(path):
    """Minimal dotenv reader: no interpolation, command execution or logging."""
    result = dict(os.environ)
    if path and Path(path).is_file():
        for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key, value = key.strip(), value.strip()
            if re.fullmatch(r"[A-Z][A-Z0-9_]*", key):
                if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                    value = value[1:-1]
                result.setdefault(key, value)
    return result


def load_json(path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise IngestError("Local JSON is unreadable; repair the file before continuing.") from None


def save_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    try:
        temp.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        temp.replace(path)
    finally:
        if temp.exists():
            temp.unlink()


def load_sources(path):
    config = load_json(path, {})
    if config.get("version") != 1 or not isinstance(config.get("sources"), list):
        raise IngestError("Config must contain version 1 and a sources array.")
    seen = set()
    for source in config["sources"]:
        sid = source.get("id", "")
        if not SAFE_ID.fullmatch(sid) or sid in seen:
            raise IngestError("Config contains an invalid or duplicate source ID.")
        seen.add(sid)
        if source.get("platform") not in CREDENTIALS and not is_feed(source):
            raise IngestError("Config contains an unsupported platform.")
        if source.get("transport", "api") != "api" and not is_feed(source):
            raise IngestError("Unsupported source transport.")
    return config["sources"]


def is_feed(source):
    return source.get("platform") in ("youtube", "web") and source.get("transport") == "atom"


def gate(source, env, allow_paid_x=False):
    if source.get("enabled") is not True:
        raise IngestError("Source is disabled in config.")
    platform = source["platform"]
    if platform == "x" and not allow_paid_x:
        raise IngestError("X requires --allow-paid-x because API reads can incur charges.")
    if platform == "reddit" and source.get("access_approved") is not True:
        raise IngestError("Reddit requires documented platform approval and access_approved=true.")
    if is_feed(source):
        if platform == "web":
            if (source.get("feed_url"), source.get("blog_id")) != (RMSO_FEED, RMSO_BLOG):
                raise IngestError("Unsupported publisher feed or unverified blog ID.")
        elif not CHANNEL.fullmatch(source.get("channel_id") or ""):
            raise IngestError("YouTube feeds require a pinned channel ID.")
    elif any(not env.get(name, "").strip() for name in CREDENTIALS[platform]):
        raise IngestError("Required platform credentials are missing.")
    handle = source.get("subreddit" if platform == "reddit" else "handle", "").lstrip("@")
    if not HANDLE.fullmatch(handle):
        raise IngestError("Source handle or subreddit is invalid.")
    return handle


class Client:
    def __init__(self, budget=None, interval=1.0):
        self.budget = 4 if budget is None else budget
        self.calls = 0
        self.interval = max(1.0, interval)
        self.last_call = None
        self.throttled = False

    def request(self, url, params=None, headers=None, form=None):
        if self.calls >= self.budget:
            raise IngestError("Request budget reached; no further network requests made.")
        if self.last_call is not None:
            time.sleep(max(0, self.interval - (time.monotonic() - self.last_call)))
        if params:
            url += "?" + urllib.parse.urlencode(params)
        body = urllib.parse.urlencode(form).encode() if form is not None else None
        request = urllib.request.Request(url, data=body, headers=headers or {}, method="POST" if form is not None else "GET")
        self.calls += 1
        self.last_call = time.monotonic()
        try:
            with urllib.request.build_opener(NoRedirect()).open(request, timeout=30) as response:
                # Bound individual responses; neither HTTP bodies nor URLs are logged.
                raw = response.read(4 * 1024 * 1024 + 1)
                if len(raw) > 4 * 1024 * 1024:
                    raise IngestError("API response exceeded the size limit.")
                if request.full_url.split("?")[0] in (YOUTUBE_FEED, RMSO_FEED):
                    return raw
                result = json.loads(raw)
                if not isinstance(result, dict):
                    raise IngestError("API returned an unexpected response shape.")
                if result.get("error") or (result.get("errors") and not result.get("data")):
                    raise IngestError("API reported an error; no response details retained.")
                return result
        except urllib.error.HTTPError as error:
            retry = error.headers.get("Retry-After", "") if error.headers else ""
            reset = error.headers.get("x-rate-limit-reset", "") if error.headers else ""
            details = ""
            if error.code == 429:
                self.throttled = True
                if retry.isdigit():
                    details += f" Retry after {min(int(retry), 86400)} seconds."
                if reset.isdigit():
                    details += f" Rate-limit reset Unix time: {int(reset)}."
                details += " No automatic retry was made."
            raise IngestError(f"API request failed with HTTP {int(error.code)}.{details}") from None
        except (urllib.error.URLError, TimeoutError, OSError):
            raise IngestError("API connection failed; no response details retained.") from None
        except (ValueError, UnicodeError):
            raise IngestError("API returned invalid JSON; no response details retained.") from None


def record(platform, sid, title, published_at, url, **extra):
    return {"id": str(sid), "platform": platform, "title": title,
            "published_at": published_at, "encounter_date": None, "url": url, **extra}


def reddit_removed(item):
    return bool(item.get("removed_by_category")) or item.get("selftext") in ("[removed]", "[deleted]")


def reddit_record(item):
    created = item.get("created_utc")
    published = stamp(datetime.fromtimestamp(created, timezone.utc)) if isinstance(created, (int, float)) else None
    rid = item.get("name") or "t3_" + item["id"]
    return record("reddit", rid, item.get("title", ""), published,
                  "https://www.reddit.com" + item.get("permalink", ""),
                  text=item.get("selftext", ""), outbound_url=item.get("url"))


def check_identity(identity, prior_identity):
    if prior_identity and identity != prior_identity:
        raise IngestError("Publisher identity changed; use a new source ID or explicitly clear both cache and state after review.")


def read_atom(raw):
    # This is a pinned, UTF-8, public Atom endpoint. No alternate hosts,
    # nested URLs, XML declarations for custom entities or media downloads.
    try:
        xml = raw.decode("utf-8-sig")
        if "\x00" in xml or re.search(r"<!\s*(?:DOCTYPE|ENTITY)\b", xml, re.I):
            raise IngestError("Unexpected XML declaration in Atom feed.")
        feed = ET.fromstring(xml)
    except (ValueError, UnicodeError, ET.ParseError):
        raise IngestError("Invalid Atom feed response.") from None
    if feed.tag != ATOM + "feed":
        raise IngestError("Expected a public Atom feed.")
    return feed


def atom_metadata(entry):
    title = entry.findtext(ATOM + "title", "").strip()
    published = entry.findtext(ATOM + "published", "")
    if (not title or not re.search(r"(?:Z|[+-]\d\d:\d\d)$", published)
            or parse_stamp(published).year < 1999):
        raise IngestError("Invalid metadata in Atom feed.")
    return title, stamp(parse_stamp(published))


def read_feed(raw, channel_id):
    feed = read_atom(raw)
    if feed.findtext(YT + "channelId") not in (channel_id, channel_id[2:]):
        raise IngestError("YouTube feed identity did not match the configured channel.")
    records = {}
    for entry in feed.findall(ATOM + "entry"):
        if entry.findtext(YT + "channelId") != channel_id:
            raise IngestError("YouTube entry identity did not match the configured channel.")
        vid = entry.findtext(YT + "videoId", "")
        title, published = atom_metadata(entry)
        if not re.fullmatch(r"[A-Za-z0-9_-]{11}", vid):
            raise IngestError("Invalid video ID in YouTube feed.")
        records[vid] = record("youtube", vid, title, published,
            "https://www.youtube.com/watch?v=" + vid,
            description=entry.findtext(MEDIA + "group/" + MEDIA + "description", ""))
    return sorted(records.values(), key=lambda row: parse_stamp(row["published_at"]), reverse=True)


def read_publisher_feed(raw):
    # Accept only the verified RMSO Blogspot identity and canonical article
    # links. Do not retain article bodies, images or third-party embeds.
    feed = read_atom(raw)
    prefix = "tag:blogger.com,1999:blog-" + RMSO_BLOG
    if feed.findtext(ATOM + "id") != prefix:
        raise IngestError("Publisher feed identity mismatch.")
    records = {}
    for entry in feed.findall(ATOM + "entry"):
        post_id = re.fullmatch(re.escape(prefix + ".post-") + r"([0-9]+)", entry.findtext(ATOM + "id", ""))
        article = entry.find(ATOM + "link[@rel='alternate']")
        href = article.get("href", "") if article is not None else ""
        if (not post_id or
                not re.fullmatch(r"https://rmsobigfoot\.blogspot\.com/\d{4}/\d{2}/[\w-]+\.html", href)):
            raise IngestError("Publisher supplied an unexpected article ID or link.")
        title, published = atom_metadata(entry)
        records[post_id[1]] = record("web", post_id[1], title, published, href)
    return sorted(records.values(), key=lambda row: parse_stamp(row["published_at"]), reverse=True)


def scan(source, env, client, max_pages, max_items, existing, prior_identity=None):
    platform = source["platform"]
    if platform == "x" and max_items < 5:
        raise IngestError("X max-items must be at least 5 to match its minimum page size.")
    handle = source.get("subreddit" if platform == "reddit" else "handle", "").lstrip("@")
    if prior_identity and (prior_identity.get("platform") != platform or prior_identity.get("configured_handle") != handle.casefold()):
        raise IngestError("Configured publisher handle changed; use a new source ID or explicitly clear both cache and state after review.")
    if is_feed(source):
        youtube = platform == "youtube"
        pinned_id = source["channel_id"] if youtube else RMSO_BLOG
        identity = {"platform": platform, "account_id": pinned_id, "configured_handle": handle.casefold()}
        check_identity(identity, prior_identity)
        raw = client.request(YOUTUBE_FEED if youtube else RMSO_FEED, {"channel_id": pinned_id} if youtube else None,
            {"User-Agent": "MappingSasquatch/1.0 (public feed reader)", "Accept": "application/atom+xml, application/xml"})
        feed = read_feed(raw, pinned_id) if youtube else read_publisher_feed(raw)
        rows = feed[:max_items]
        return rows, set(), {
            "archive_complete": False, "mode": platform + "_atom", "pages_fetched": 1,
            "items_observed": len(feed), "scan_capped": len(feed) > len(rows),
            "pagination_remaining": False, "continuation_saved": False,
            "newest_observed_id": rows[0]["id"] if rows else None,
            "observed_ids": [row["id"] for row in rows], "cached_ids_revalidated": False,
            "resolved_identity": identity,
        }
    rows, deleted, seen = [], set(), []
    continuation = None
    pages = 0
    revalidated = False
    identity = None
    headers = {}
    if platform == "youtube":
        params = {"part": "contentDetails", "key": env["YOUTUBE_API_KEY"]}
        expected_id = source.get("channel_id")
        if expected_id:
            if not CHANNEL.fullmatch(expected_id):
                raise IngestError("Configured YouTube channel ID is invalid.")
            params["id"] = expected_id
        else:
            params["forHandle"] = "@" + handle
        response = client.request("https://www.googleapis.com/youtube/v3/channels", params)
        items = response.get("items", [])
        if len(items) != 1:
            raise IngestError("YouTube channel could not be uniquely resolved.")
        if expected_id and items[0].get("id") != expected_id:
            raise IngestError("YouTube channel identity did not match the configured ID.")
        resolved_id = items[0].get("id")
        if not resolved_id or not CHANNEL.fullmatch(resolved_id):
            raise IngestError("YouTube returned an invalid channel identity.")
        identity = {"platform": platform, "account_id": resolved_id, "configured_handle": handle.casefold()}
        check_identity(identity, prior_identity)
        playlist = items[0]["contentDetails"]["relatedPlaylists"]["uploads"]
    elif platform == "x":
        headers = {"Authorization": "Bearer " + env["X_BEARER_TOKEN"]}
        response = client.request("https://api.x.com/2/users/by/username/" + urllib.parse.quote(handle), headers=headers)
        uid = response.get("data", {}).get("id")
        if not uid or not str(uid).isdigit():
            raise IngestError("X account could not be resolved.")
        if source.get("user_id") is not None and str(source["user_id"]) != str(uid):
            raise IngestError("X publisher identity did not match the configured user ID.")
        identity = {"platform": platform, "account_id": str(uid), "configured_handle": handle.casefold()}
        check_identity(identity, prior_identity)
    else:
        basic = base64.b64encode((env["REDDIT_CLIENT_ID"] + ":" + env["REDDIT_CLIENT_SECRET"]).encode()).decode()
        token = client.request("https://www.reddit.com/api/v1/access_token",
            headers={"Authorization": "Basic " + basic, "User-Agent": env["REDDIT_USER_AGENT"]},
            form={"grant_type": "refresh_token", "refresh_token": env["REDDIT_REFRESH_TOKEN"]})
        access = token.get("access_token")
        if not access:
            raise IngestError("Reddit OAuth token exchange failed.")
        headers = {"Authorization": "Bearer " + access, "User-Agent": env["REDDIT_USER_AGENT"]}
        # Revalidate every retained post before adding new candidates. No author data.
        existing_ids = list(existing)
        for offset in range(0, len(existing_ids), 100):
            batch = existing_ids[offset:offset + 100]
            verified = client.request("https://oauth.reddit.com/api/info", {"id": ",".join(batch)}, headers)
            if not isinstance(verified.get("data", {}).get("children"), list):
                raise IngestError("Reddit returned an unexpected validation response.")
            found = set()
            for child in verified.get("data", {}).get("children", []):
                item = child.get("data", {})
                rid = item.get("name", "")
                if rid in batch and not reddit_removed(item):
                    rows.append(reddit_record(item))
                    found.add(rid)
            deleted.update(set(batch) - found)
        revalidated = True
    while pages < max_pages and len(seen) < max_items:
        count = min(max_items - len(seen), 50 if platform == "youtube" else 100)
        if platform == "x" and count < 5:
            # Preserve the hard paid-resource request cap, even with partial pages.
            break
        if platform == "youtube":
            params = {"part": "snippet,contentDetails", "playlistId": playlist, "maxResults": count,
                      "key": env["YOUTUBE_API_KEY"]}
            if continuation:
                params["pageToken"] = continuation
            data = client.request("https://www.googleapis.com/youtube/v3/playlistItems", params)
            if not isinstance(data.get("items"), list):
                raise IngestError("YouTube returned an unexpected playlist response.")
            for item in data.get("items", []):
                details, snippet = item.get("contentDetails", {}), item.get("snippet", {})
                vid = details.get("videoId")
                if vid:
                    seen.append(vid)
                    if snippet.get("title") in ("Private video", "Deleted video"):
                        deleted.add(vid)
                    else:
                        rows.append(record(platform, vid, snippet.get("title", ""),
                            details.get("videoPublishedAt"), "https://www.youtube.com/watch?v=" + vid,
                            description=snippet.get("description", "")))
            continuation = data.get("nextPageToken")
        elif platform == "x":
            params = {"max_results": count, "post.fields": "created_at,entities,note_post"}
            if continuation:
                params["pagination_token"] = continuation
            data = client.request(f"https://api.x.com/2/users/{uid}/tweets", params, headers)
            if "meta" not in data and "data" not in data:
                raise IngestError("X returned an unexpected timeline response.")
            for item in data.get("data", []):
                rid = str(item["id"])
                seen.append(rid)
                rows.append(record(platform, rid, "", item.get("created_at"),
                    "https://x.com/i/web/status/" + rid,
                    text=item.get("note_post", {}).get("text", item.get("text", ""))))
            continuation = data.get("meta", {}).get("next_token")
        else:
            params = {"limit": count, "raw_json": 1}
            if continuation:
                params["after"] = continuation
            data = client.request("https://oauth.reddit.com/r/" + urllib.parse.quote(handle) + "/new", params, headers)
            listing = data.get("data", {})
            if not isinstance(listing.get("children"), list):
                raise IngestError("Reddit returned an unexpected listing response.")
            for child in listing.get("children", []):
                item = child.get("data", {})
                if child.get("kind") != "t3" or not item.get("id"):
                    continue
                rid = item.get("name") or "t3_" + item["id"]
                seen.append(rid)
                if reddit_removed(item):
                    deleted.add(rid)
                else:
                    rows.append(reddit_record(item))
            continuation = listing.get("after")
        pages += 1
        if not continuation:
            break
    accepted = set(seen[:max_items])
    rows = [row for row in rows if row["id"] in accepted or row["id"] in existing]
    return rows, deleted, {
        "archive_complete": False, "mode": "bounded_recent_scan", "pages_fetched": pages,
        "items_observed": len(seen), "scan_capped": bool(continuation) or len(seen) > max_items,
        "pagination_remaining": bool(continuation), "continuation_saved": False,
        "newest_observed_id": seen[0] if seen else None,
        "observed_ids": seen, "cached_ids_revalidated": revalidated,
        "resolved_identity": identity,
    }


def fresh_records(records, now):
    return {row["id"]: row for row in records if isinstance(row, dict) and row.get("id")
            and parse_stamp(row.get("expires_at")) > now
            and parse_stamp(row.get("fetched_at")) > now - timedelta(hours=24)}


def upsert(existing, rows, deleted, now, retention_hours):
    result = dict(existing)
    for row in rows:
        result[row["id"]] = {**row, "fetched_at": stamp(now),
            "expires_at": stamp(now + timedelta(hours=min(24, retention_hours)))}
    for rid in deleted:
        result.pop(rid, None)
    return result


def coverage_summary(scan_result, prior_newest):
    result = dict(scan_result)
    observed = result.pop("observed_ids")
    result["previous_newest_seen"] = prior_newest in observed if prior_newest else None
    result["possible_gap"] = bool(prior_newest and prior_newest not in observed and observed)
    result["historical_coverage"] = "incomplete; recent discovery only; deletions and edits can occur between scans"
    return result


def is_link_or_reparse(path):
    if not path.exists() and not path.is_symlink():
        return False
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))


def confined_cache_folder(data_dir, sid):
    if not SAFE_ID.fullmatch(sid) or is_link_or_reparse(data_dir):
        raise IngestError("Cache location is not a safe direct source folder.")
    root = data_dir.resolve()
    folder = data_dir / sid
    if is_link_or_reparse(folder) or folder.resolve().parent != root:
        raise IngestError("Cache folder links and junctions are not followed.")
    for name in ("records.json", "records.json.tmp", "state.json", "state.json.tmp"):
        target = folder / name
        if is_link_or_reparse(target) or target.resolve().parent != folder.resolve():
            raise IngestError("Cache file links and junctions are not followed.")
    return folder


def purge(source, data_dir, now):
    folder = confined_cache_folder(data_dir, source["id"])
    path = folder / "records.json"
    # Remove a leftover atomic-write file after an interrupted prior run.
    leftover = folder / "records.json.tmp"
    if leftover.exists():
        leftover.unlink()
    cached = load_json(path, [])
    remaining = fresh_records(cached, now)
    if path.exists():
        save_json(path, list(remaining.values()))
    return remaining, len(cached) - len(remaining)


def purge_all(sources, data_dir, now, only_id=None):
    if is_link_or_reparse(data_dir):
        raise IngestError("Cache root links and junctions are not followed.")
    configured = {source["id"] for source in sources}
    candidates = set(configured)
    if data_dir.exists():
        # Direct children only: no walk, recursion, directory deletion or link traversal.
        for folder in data_dir.iterdir():
            if SAFE_ID.fullmatch(folder.name) and (is_link_or_reparse(folder) or folder.is_dir()):
                candidates.add(folder.name)
    if only_id:
        candidates &= {only_id}
    if not candidates and only_id:
        raise IngestError("No matching configured source or direct cache folder found.")
    results = []
    for sid in sorted(candidates):
        result = {"source_id": sid, "orphaned": sid not in configured}
        try:
            result["purged_items"] = purge({"id": sid}, data_dir, now)[1]
            result["status"] = "purged"
        except IngestError as error:
            result.update({"status": "skipped", "message": str(error)})
        results.append(result)
    return results


def run_source(source, args, env, client=None, now=None):
    gate(source, env, args.allow_paid_x)
    now = now or utcnow()
    folder = confined_cache_folder(args.data_dir, source["id"])
    state_path = folder / "state.json"
    state = load_json(state_path, {})
    existing, purged = purge(source, args.data_dir, now)
    state.update({"source_id": source["id"], "platform": source["platform"],
                  "last_attempt_at": stamp(now), "status": "running"})
    save_json(state_path, state)
    client = client or Client(args.request_budget, args.interval)
    start_calls = client.calls
    try:
        rows, deleted, result = scan(source, env, client, args.max_pages, args.max_items, existing, state.get("resolved_identity"))
        resolved_identity = result.pop("resolved_identity", None)
        coverage = coverage_summary(result, state.get("newest_observed_id"))
        base = existing
        if source["platform"] == "x" or is_feed(source):
            base = {}
            coverage["cache_mode"] = "replace_with_current_window"
        elif source["platform"] == "youtube" and not state.get("resolved_identity"):
            base = {}
        if is_feed(source):
            # Keep a small deduplication cursor across the short-lived metadata cache.
            # Initial scan establishes a baseline instead of reporting old uploads as new.
            kind = "video" if source["platform"] == "youtube" else "post"
            cursor = "recent_" + kind + "_ids"
            seen_ids = state.get(cursor, [])
            items = result["observed_ids"]
            coverage["baseline"] = cursor not in state
            coverage["new_" + kind + "_ids"] = [] if coverage["baseline"] else [v for v in items if v not in seen_ids]
            coverage["newest_publication"] = rows[0]["published_at"] if rows else None
            if state.get("newest_observed_id") and not items:
                coverage["possible_gap"] = True
        merged = upsert(base, rows, deleted, now, args.retention_hours)
        save_json(folder / "records.json", list(merged.values()))
        if is_feed(source):
            state[cursor] = list(dict.fromkeys(items + seen_ids))[:100]
        state.update({"last_success_at": stamp(now), "status": "success", "last_error": None,
                      "cache_count": len(merged), "purged_count": purged, "requests": client.calls - start_calls,
                      "coverage": coverage})
        if resolved_identity:
            state["resolved_identity"] = resolved_identity
        if coverage["newest_observed_id"]:
            state["newest_observed_id"] = coverage["newest_observed_id"]
        save_json(state_path, state)
        return {"source_id": source["id"], "status": "success", "cached_items": len(merged),
                "resolved_identity": resolved_identity, "coverage": coverage}
    except Exception as error:
        # Unexpected exceptions may contain credentials/response data: never render them.
        safe_error = str(error) if isinstance(error, IngestError) else "Ingestion failed; no sensitive error details retained."
        # A failed revalidation cannot leave potentially deleted social content displayed.
        if source["platform"] in ("reddit", "x"):
            save_json(folder / "records.json", [])
            state["cache_count"] = 0
        state.update({"status": "failed", "last_error": safe_error, "requests": client.calls - start_calls})
        save_json(state_path, state)
        raise IngestError(safe_error) from None


def parser():
    value = argparse.ArgumentParser(description=__doc__)
    value.add_argument("--config", type=Path, default=ROOT / "config/source-streams.json")
    value.add_argument("--env-file", type=Path, default=ROOT / ".env.ingest.local")
    value.add_argument("--data-dir", type=Path, default=ROOT / "data/ingest")
    mode = value.add_mutually_exclusive_group()
    mode.add_argument("--execute", action="store_true")
    mode.add_argument("--watch-youtube", action="store_true",
                      help="Poll enabled, pinned public YouTube Atom feeds once without reading credentials.")
    mode.add_argument("--watch-publishers", action="store_true",
                      help="Poll enabled public blog feeds once without reading credentials.")
    mode.add_argument("--purge-only", action="store_true")
    value.add_argument("--source")
    value.add_argument("--allow-paid-x", action="store_true")
    value.add_argument("--max-pages", type=int, default=1)
    value.add_argument("--max-items", type=int, default=None)
    value.add_argument("--request-budget", type=int,
                       help="Maximum HTTP requests (1-30). Defaults to one per selected public feed, or four for API runs.")
    value.add_argument("--interval", type=float, default=1.0)
    value.add_argument("--retention-hours", type=float, default=24)
    return value


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if not 1 <= args.max_pages <= 10 or (args.request_budget is not None and not 1 <= args.request_budget <= 30):
            raise IngestError("Use max-pages 1-10 and request-budget 1-30.")
        if not math.isfinite(args.interval) or not math.isfinite(args.retention_hours) or args.interval < 1 or not 0 < args.retention_hours <= 24:
            raise IngestError("Use interval >=1 second and retention-hours >0 and <=24.")
        if args.max_items is not None and not 1 <= args.max_items <= 100:
            raise IngestError("Use max-items 1-100.")
        sources = load_sources(args.config)
        chosen = [source for source in sources if not args.source or source["id"] == args.source]
        if args.purge_only:
            results = purge_all(sources, args.data_dir, utcnow(), args.source)
        elif args.watch_youtube or args.watch_publishers:
            if args.allow_paid_x:
                raise IngestError("Public feed watches cannot enable X requests.")
            platform = "youtube" if args.watch_youtube else "web"
            feeds = [source for source in chosen if source["platform"] == platform and
                     is_feed(source) and source.get("enabled") is True]
            budget = args.request_budget if args.request_budget is not None else min(len(feeds), 30)
            if not feeds or len(feeds) > budget:
                raise IngestError("No matching enabled feeds or request budget too small for all selected feeds.")
            for source in feeds:
                gate(source, {})
            identity_key = "channel_id" if args.watch_youtube else "blog_id"
            if len({s[identity_key] for s in feeds}) != len(feeds):
                raise IngestError("Duplicate publisher ID in enabled feeds.")
            args.max_items = args.max_items or 50
            client = Client(budget, args.interval)
            results = []
            for source in feeds:
                if client.throttled:
                    results.append({"source_id": source["id"], "status": "skipped", "message": "Rate limited."})
                    continue
                try:
                    results.append(run_source(source, args, {}, client))
                except IngestError as error:
                    results.append({"source_id": source["id"], "status": "failed", "message": str(error)})
            print(json.dumps(results, indent=2))
            return int(any(result["status"] != "success" for result in results))
        elif not chosen:
            raise IngestError("No matching source found.")
        elif args.execute:
            if not args.source:
                raise IngestError("Execution requires one explicit --source ID.")
            source = chosen[0]
            args.max_items = args.max_items or (10 if source["platform"] == "x" else 50)
            if source["platform"] == "x" and args.max_items < 5:
                raise IngestError("X max-items must be at least 5 to match its minimum page size.")
            results = run_source(source, args, {} if is_feed(source) else load_env(args.env_file))
        else:
            results = {"mode": "plan_only_no_network_no_writes", "sources": [
                {"id": source["id"], "platform": source["platform"], "enabled": source.get("enabled") is True,
                 "transport": source.get("transport", "api"),
                 "requires": [] if is_feed(source) else list(CREDENTIALS[source["platform"]]), "archive_complete": False}
                for source in chosen]}
        print(json.dumps(results, indent=2))
        return 0
    except IngestError as error:
        print(json.dumps({"status": "blocked_or_failed", "message": str(error)}), file=sys.stderr)
        return 1
    except Exception:
        print(json.dumps({"status": "failed", "message": "Local configuration or storage error; details withheld."}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
