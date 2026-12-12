"""Review-only BFRO refresh. No network or writes occur on import.

Requires Python 3.11+, standard library only. See scrape_bfro.md before use.
Existing application data is never overwritten. Execution requires --run.
"""

import argparse
import hashlib
import json
import re
import time
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.robotparser import RobotFileParser


ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "https://www.bfro.net"
AGENT = "no_op"
MAX_BYTES = 5_000_000
LABELS = (
    "YEAR", "SEASON", "MONTH", "DATE", "STATE", "PROVINCE", "COUNTRY",
    "COUNTY", "LOCATION DETAILS", "NEAREST TOWN", "NEAREST ROAD",
    "OBSERVED", "ALSO NOTICED", "OTHER WITNESSES", "OTHER STORIES",
    "TIME AND CONDITIONS", "ENVIRONMENT",
)


def safe_url(value):
    """Only public BFRO HTTPS pages; never follow off-site redirects."""
    url = urlsplit(value)
    if url.hostname not in {"www.bfro.net", "bfro.net"} or url.scheme not in {"http", "https"}:
        raise ValueError("URL outside BFRO")
    if url.username or url.password or url.port not in {None, 80, 443}:
        raise ValueError("Unexpected URL credentials or port")
    return ORIGIN + (url.path or "/") + ("?" + url.query if url.query else "")


class SafeRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Also check robots and pacing on redirect targets.
        target = safe_url(newurl)
        if not self.client.allowed(target):
            raise RuntimeError("Redirect blocked by robots.txt")
        self.client.pause()
        return super().redirect_request(req, fp, code, msg, headers, target)


class Page(HTMLParser):
    """Extract readable text and links without executing HTML or JavaScript."""
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.parts, self.links = [], []
        self.hidden = 0
        self.feed(html)
        self.text = re.sub(r"[ \t\r\f\v]+", " ", "".join(self.parts))
        self.text = re.sub(r"\n\s*\n+", "\n", self.text).strip()

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden += 1
        if not self.hidden:
            if tag in {"p", "br", "div", "tr", "h1", "h2", "hr", "li", "title"}:
                self.parts.append("\n")
            if tag == "a":
                self.links.extend(v for k, v in attrs if k == "href" and v)

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.hidden = max(0, self.hidden - 1)
        if not self.hidden and tag in {"p", "div", "tr", "h1", "h2", "title"}:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def access_challenge(html):
    # Challenge labels belong in page titles/headings, not arbitrary witness prose.
    headings = re.findall(r"<(?:title|h1)[^>]*>(.*?)</(?:title|h1)>", html, re.I | re.S)
    return (any(re.search(r"captcha|verify you are human|just a moment|access denied", Page(text).text, re.I)
                for text in headings)
            or bool(re.search(r"/cdn-cgi/challenge-platform/", html, re.I)))


class Client:
    def __init__(self, directory, delay, agent=AGENT):
        self.directory, self.delay, self.last = directory, delay, 0
        self.agent = agent
        self.robots = None
        redirect = SafeRedirect()
        redirect.client = self
        self.opener = build_opener(redirect)

    def allowed(self, url):
        return (urlsplit(url).path == "/robots.txt" if self.robots is None
                else self.robots.can_fetch(self.agent, url))

    def pause(self):
        time.sleep(max(0, self.delay - (time.monotonic() - self.last)))
        self.last = time.monotonic()

    def get(self, url, name):
        url = safe_url(url)
        if not self.allowed(url):
            raise RuntimeError("Access disallowed by robots.txt: " + url)
        self.pause()
        request = Request(url, headers={"User-Agent": self.agent, "Accept": "text/html,text/plain"})
        # No automatic retries: 403, 429, challenges, and network errors stop the run.
        with self.opener.open(request, timeout=30) as response:
            data = response.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                raise RuntimeError("Response exceeds 5 MB")
            mime = response.headers.get_content_type()
            if mime not in {"text/html", "text/plain", "application/xhtml+xml"}:
                raise RuntimeError("Unexpected response type: " + mime)
            text = data.decode(response.headers.get_content_charset() or "windows-1252", errors="replace")
            if access_challenge(text):
                raise RuntimeError("Access challenge detected; stopping")
            (self.directory / name).write_bytes(data)
            return text, {
                "requested_url": url, "final_url": response.url,
                "retrieved_at": datetime.now(timezone.utc).isoformat(),
                "sha256": hashlib.sha256(data).hexdigest(), "snapshot": name,
                "last_modified": response.headers.get("Last-Modified"),
            }

    def load_robots(self):
        try:
            text, _ = self.get(ORIGIN + "/robots.txt", "robots.txt")
        except HTTPError as error:
            if error.code != 404:
                raise
            # A missing robots file supplies no crawl rules. Other failures still stop.
            text = ""
            (self.directory / "robots-status.json").write_text(
                json.dumps({"url": ORIGIN + "/robots.txt", "http_status": 404,
                            "interpretation": "no_robots_file", "delay_seconds": self.delay}),
                encoding="utf-8")
        if "<html" in text.lower():
            raise RuntimeError("robots.txt returned HTML; review access manually")
        self.robots = RobotFileParser()
        self.robots.parse(text.splitlines())
        self.delay = max(self.delay, self.robots.crawl_delay(self.agent) or 0)
        rate = self.robots.request_rate(self.agent)
        if rate:
            self.delay = max(self.delay, rate.seconds / rate.requests)


def report_id(url):
    parsed = urlsplit(url)
    if parsed.path.lower() != "/gdb/show_report.asp":
        return None
    value = parse_qs(parsed.query).get("id", [""])[0]
    return int(value) if value.isdigit() else None


PARSER_VERSION = "2.0"


class ReportUnavailable(ValueError):
    """A source page explicitly says the requested report is unavailable."""


def parse_report(html, expected_id):
    page = Page(html)
    body = page.text
    marker = re.search(r"Report\s*#\s*(\d+)\s*\(Class\s+([ABC])\)", body, re.I)
    if not marker and re.search(r"Sorry\s*--\s*Report\s*['\"]?" + str(expected_id) + r"['\"]?\s+was not found", body, re.I):
        raise ReportUnavailable("Source explicitly reports not found (HTTP page may still be 200)")
    if not marker or int(marker[1]) != expected_id:
        raise ValueError("Report identity/class missing or mismatched")
    # Only labeled source values are proposed; retain source wording and date precision.
    body = body[marker.end():]
    # Real field labels are span.field nodes. Bare labels in witness prose must
    # remain part of that prose (including embedded updates describing other events).
    span_pattern = r"<span\b(?=[^>]*\bclass\s*=\s*(?:[\"']field[\"']|field(?=\s|>)))[^>]*>(.*?)</span>"
    def mark_field(match):
        label = Page(match[1]).text.strip().rstrip(":").upper()
        return "\x1e" + label + "\x1f" if label in LABELS else match[0]
    marked = Page(re.sub(span_pattern, mark_field, html, flags=re.I | re.S)).text
    follow_pattern = r"Follow-up investigation report(?:\s+by\s+[^:\n]+)?\s*:"
    footer_pattern = r"Explanation of the report classification|Copyright\s*\u00a9"
    fields = {}
    matches = list(re.finditer(r"\x1e(" + "|".join(LABELS) + r")\x1f", marked))
    if not matches:
        raise ValueError("No structured source field labels found")
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(marked)
        value = marked[match.end():end]
        value = re.split(follow_pattern + "|" + footer_pattern, value, maxsplit=1, flags=re.I)[0]
        key = match[1].lower().replace(" ", "_")
        if key in fields:
            raise ValueError("Duplicate field label requires manual review: " + key)
        fields[key] = value.strip()
    missing = [key for key in ("year", "observed") if not fields.get(key)]
    if not any(fields.get(k) for k in ("state", "province", "country")):
        missing.append("region")
    # Missing published fields are source gaps, not failed extraction. No values
    # are inferred from dates, neighboring fields, map points, or the old dataset.
    title_match = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
    follow_heading = re.search(follow_pattern, body, re.I)
    follow_up = re.split(footer_pattern, body[follow_heading.end():], maxsplit=1, flags=re.I)[0].strip() if follow_heading else None
    return {"title": Page(title_match[1]).text if title_match else None,
            "parser_version": PARSER_VERSION,
            "follow_up": follow_up,
            "follow_up_heading": follow_heading[0] if follow_heading else None,
            "source_missing_fields": missing,
            "source_field_presence": {key: {"present": key in fields, "nonempty": bool(fields.get(key))} for key in ("year", "observed", "state", "province", "country")},
            "report_text": re.split(footer_pattern, body, maxsplit=1, flags=re.I)[0].strip(),
            "sightingClass": "Class " + marker[2].upper(), "source_fields": fields,
            "position": None, "coordinate_status": "requires_manual_source_review",
            "date_status": "source_wording_preserved_no_inferred_day_or_time"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="Explicitly start network requests")
    parser.add_argument("--ids", help="Comma-separated report IDs; default: IDs already in the local dataset")
    parser.add_argument("--limit", type=int, default=10, help="Maximum reports to fetch (default 10)")
    parser.add_argument("--delay", type=float, default=5, help="Seconds between requests, minimum 5")
    parser.add_argument("--discover", action="store_true", help="Also discover reports via BFRO geographic index links")
    parser.add_argument("--max-index-pages", type=int, default=10)
    parser.add_argument("--listing-url", help="Fetch one known geographic listing before the selected reports")
    args = parser.parse_args()
    if not args.run:
        parser.error("No requests made. Review this script, then supply --run to execute.")
    if args.limit < 1 or args.delay < 5 or args.max_index_pages < 1:
        parser.error("Positive limits and --delay >= 5 required")

    source = ROOT / "data/BFRO-reports-states-map.json"
    original = json.loads(source.read_text(encoding="utf-8-sig"))
    existing = {}
    for rows in original.values():
        for row in rows:
            existing.setdefault(int(row["bfroReportId"]), []).append(row)
    ids = sorted(existing)
    if args.ids:
        if not re.fullmatch(r"\d+(,\d+)*", args.ids):
            parser.error("--ids must be comma-separated integers")
        ids = sorted(set(map(int, args.ids.split(","))))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    out = ROOT / "data/analysis/bfro-refresh" / stamp
    out.mkdir(parents=True, exist_ok=False)
    client = Client(out, args.delay)
    summary = {"status": "running", "options": vars(args), "reports_saved": 0,
               "input_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
               "discovered_ids": [], "index_pages": [], "errors": []}
    try:
        client.load_robots()
        if args.listing_url:
            listing_url = safe_url(args.listing_url)
            if not re.fullmatch(r"/gdb/(?:state_listing|county_listing|show_county_reports)\.asp", urlsplit(listing_url).path, re.I):
                raise ValueError("Expected a geographic listing URL")
            html, provenance = client.get(listing_url, "listing.html")
            page = Page(html)
            listing = {"provenance": provenance, "text": page.text,
                       "report_ids": sorted({rid for href in page.links
                                             if (rid := report_id(urljoin(listing_url, href))) is not None})}
            (out / "listing.json").write_text(json.dumps(listing, indent=2), encoding="utf-8")
        if args.discover:
            queue, seen, found = [ORIGIN + "/GDB/"], set(), set()
            while queue and len(seen) < args.max_index_pages:
                url = queue.pop(0)
                if url in seen:
                    continue
                seen.add(url)
                html, provenance = client.get(url, f"index-{len(seen)}.html")
                summary["index_pages"].append(provenance)
                for href in Page(html).links:
                    try:
                        link = safe_url(urljoin(url, href))
                    except ValueError:
                        continue
                    rid = report_id(link)
                    if rid is not None:
                        found.add(rid)
                    elif re.fullmatch(r"/gdb/(?:|default\.asp|state_listing\.asp|county_listing\.asp|show_county_reports\.asp)", urlsplit(link).path, re.I):
                        if link not in seen and link not in queue:
                            queue.append(link)
            summary["discovered_ids"] = sorted(found)
            summary["discovery_truncated"] = bool(queue)
            ids = sorted(set(ids) | found)
        summary["available_report_count"] = len(ids)
        summary["selected_ids"] = ids[:args.limit]
        summary["reports_truncated"] = len(ids) > args.limit
        for rid in ids[:args.limit]:
            url = f"{ORIGIN}/GDB/show_report.asp?id={rid}"
            try:
                html, provenance = client.get(url, f"report-{rid}.html")
            except HTTPError as error:
                if error.code in {404, 410}:
                    summary["errors"].append({"id": rid, "status": error.code, "action": "retain_existing_report"})
                    continue
                raise
            proposed = parse_report(html, rid)
            old = existing.get(rid, [])
            flags = ["coordinates_unverified", "manual_review_required"]
            if len(old) > 1:
                flags.append("duplicate_existing_id")
            for row in old:
                state = proposed["source_fields"].get("state")
                if state and state.casefold() != (row.get("state") or "").casefold():
                    flags.append("published_state_differs_from_existing")
                if proposed["sightingClass"] != row.get("sightingClass"):
                    flags.append("classification_changed")
            result = {"bfroReportId": rid, "provenance": provenance, "existing": old,
                      "proposed": proposed, "flags": sorted(set(flags))}
            (out / f"report-{rid}.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
            summary["reports_saved"] += 1
            print(f"Saved report {rid} for review", flush=True)
        summary["status"] = "completed"
    except Exception as error:
        summary["status"] = "stopped"
        summary["errors"].append({"error": str(error)})
        raise
    finally:
        (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        print(f"Review output: {out}", flush=True)


if __name__ == "__main__":
    main()
