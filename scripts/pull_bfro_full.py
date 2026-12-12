"""Resumable full BFRO report pull. Sequential; --rps is a ceiling, not a target.

Downloads linked geography pages and reports plus IDs from the local dataset.
Only writes inside data/analysis/bfro-refresh/<run-name>. Never applies updates.
"""

import argparse
import hashlib
import json
import os
import random
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit

from scrape_bfro import Client, ORIGIN, Page, ROOT, ReportUnavailable, parse_report, report_id, safe_url


def now():
    return datetime.now(timezone.utc).isoformat()


def save(path, value):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")
    # Windows scanners/readers can briefly hold the destination without delete sharing.
    # Retry the local atomic rename only; this never repeats a web request.
    for attempt in range(8):
        try:
            temporary.replace(path)
            return
        except PermissionError:
            if attempt == 7:
                raise
            time.sleep(min(0.05 * 2 ** attempt, 1))


def canonical(url):
    parsed = urlsplit(safe_url(url))
    query = {k.lower(): v for k, v in parse_qsl(parsed.query, keep_blank_values=True)}
    path = parsed.path.lower()
    if path == "/gdb/default.asp":
        path = "/gdb/"
    if path == "/gdb/show_report.asp":
        return f"{ORIGIN}/GDB/show_report.asp?id={int(query['id'])}"
    if path == "/gdb/show_county_reports.asp":
        # Observed dropdown: AB includes classes A, B, and C.
        query["show"] = "AB"
    if "state" in query:
        query["state"] = query["state"].lower()
    return ORIGIN + path + ("?" + urlencode(sorted(query.items())) if query else "")


def index_url(url):
    return bool(re.fullmatch(
        r"/gdb/(?:|default\.asp|state_listing\.asp|county_listing\.asp|show_county_reports\.asp|newadd\.asp)",
        urlsplit(url).path, re.I))


class CachedClient(Client):
    def __init__(self, directory, rps):
        super().__init__(directory, 1 / rps, agent="MappingSasquatchResearch/1.0")
        self.requests = 0
        self.robots_checked = 0

    def pause(self):
        if (self.directory.parent / "STOP").exists():
            raise InterruptedError("STOP file present")
        interval = self.delay + random.uniform(0, min(0.05, self.delay / 4))
        time.sleep(max(0, interval - (time.monotonic() - self.last)))
        self.last = time.monotonic()
        self.requests += 1

    def load_robots(self):
        super().load_robots()
        self.robots_checked = time.monotonic()

    def page(self, url):
        key = hashlib.sha256(url.encode()).hexdigest()
        meta = self.directory / (key + ".json")
        if meta.exists():
            result = json.loads(meta.read_text(encoding="utf-8"))
            if result.get("status") in {404, 410}:
                return result
            raw = self.directory / result["provenance"]["snapshot"]
            if raw.exists() and hashlib.sha256(raw.read_bytes()).hexdigest() == result["provenance"]["sha256"]:
                return result
            raise RuntimeError("Cached snapshot missing or changed: " + str(raw))
        if time.monotonic() - self.robots_checked > 3600:
            self.load_robots()
        try:
            html, provenance = self.get(url, key + ".html")
            result = {"status": 200, "html": html, "provenance": provenance}
        except HTTPError as error:
            if error.code not in {404, 410}:
                raise
            result = {"status": error.code, "url": url, "retrieved_at": now()}
        save(meta, result)
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--rps", type=float, default=5, help="Maximum request starts/second; 0 < rps <= 5")
    parser.add_argument("--run-name", required=True, help="Reuse the same name to resume")
    parser.add_argument("--max-index-pages", type=int, default=10000, help="Stop, not silently truncate, if exceeded")
    args = parser.parse_args()
    if not args.run or not 0 < args.rps <= 5 or args.max_index_pages < 1:
        parser.error("Require --run, 0 < --rps <= 5, and a positive index limit")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", args.run_name):
        parser.error("Run name must contain only letters, digits, underscores, hyphens")
    out = ROOT / "data/analysis/bfro-refresh" / args.run_name
    out.mkdir(parents=True, exist_ok=True)
    # An OS-held lock releases automatically if the process crashes.
    lock = (out / "run.lock").open("a+b")
    lock.seek(0)
    if os.name == "nt":
        import msvcrt
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            raise SystemExit("This run already has a worker")
    else:
        import fcntl
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    (out / "cache").mkdir(exist_ok=True)
    (out / "reports").mkdir(exist_ok=True)
    (out / "indexes").mkdir(exist_ok=True)
    snapshot = out / "input.json"
    if not snapshot.exists():
        snapshot.write_bytes((ROOT / "data/BFRO-reports-states-map.json").read_bytes())
    existing = {}
    for rows in json.loads(snapshot.read_text(encoding="utf-8-sig")).values():
        for row in rows:
            existing.setdefault(int(row["bfroReportId"]), []).append(row)
    client = CachedClient(out / "cache", args.rps)
    state_file = out / "checkpoint.json"
    state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else {
        "started_at": now(), "index_queue": [canonical(ORIGIN + "/GDB/")],
        "indexes_done": [], "discovered_ids": [], "discovery_complete": False,
        "reports_done": [], "parse_failures": [], "missing_reports": [], "missing_indexes": [],
    }
    state.update(status="running", pid=os.getpid(), requested_rps=args.rps)
    state.pop("error", None)
    found, done_indexes, done_reports = set(state["discovered_ids"]), set(state["indexes_done"]), set(state["reports_done"])

    def checkpoint():
        state.update(updated_at=now(), discovered_ids=sorted(found),
                     indexes_done=sorted(done_indexes), reports_done=sorted(done_reports))
        save(state_file, state)
        save(out / "status.json", {
            "status": state["status"], "pid": os.getpid(), "started_at": state["started_at"],
            "updated_at": state["updated_at"], "phase": "reports" if state["discovery_complete"] else "discovery",
            "indexes_saved": len(done_indexes), "indexes_pending": len(state["index_queue"]),
            "reports_discovered": len(found), "existing_report_ids": len(existing),
            "reports_targeted_so_far": len(found | set(existing)), "reports_processed": len(done_reports),
            "parse_failures": len(state["parse_failures"]), "missing_reports": len(state["missing_reports"]),
            "missing_indexes": len(state["missing_indexes"]), "requests_this_process": client.requests,
            "minimum_request_interval_seconds": client.delay, "error": state.get("error"),
        })

    try:
        checkpoint()
        client.load_robots()
        while state["index_queue"]:
            if len(done_indexes) >= args.max_index_pages:
                raise RuntimeError("Index safety limit reached; discovery incomplete")
            if (out / "STOP").exists():
                raise InterruptedError("STOP file present")
            url = state["index_queue"][0]
            fetched = client.page(url)
            if fetched["status"] != 200:
                state["missing_indexes"].append(url)
            else:
                page = Page(fetched["html"])
                links, report_links = [], []
                for href in page.links:
                    try:
                        target = canonical(urljoin(url, href))
                    except (ValueError, KeyError):
                        continue
                    rid = report_id(target)
                    if rid is not None:
                        found.add(rid)
                        report_links.append({"id": rid, "url": target})
                    elif index_url(target):
                        links.append(target)
                save(out / "indexes" / (hashlib.sha256(url.encode()).hexdigest() + ".json"),
                     {"url": url, "provenance": fetched["provenance"], "text": page.text,
                      "report_links": report_links, "index_links": sorted(set(links))})
                for target in links:
                    if target not in done_indexes and target not in state["index_queue"]:
                        state["index_queue"].append(target)
            done_indexes.add(url)
            state["index_queue"].pop(0)
            checkpoint()
            print(f"Indexes {len(done_indexes)}; pending {len(state['index_queue'])}; discovered reports {len(found)}", flush=True)
        state["discovery_complete"] = True
        checkpoint()
        if not found:
            raise RuntimeError("No report IDs discovered; inspect source markup before proceeding")
        targets = sorted(found | set(existing))
        for rid in targets:
            if rid in done_reports:
                continue
            if (out / "STOP").exists():
                raise InterruptedError("STOP file present")
            url = f"{ORIGIN}/GDB/show_report.asp?id={rid}"
            fetched = client.page(url)
            result = {"bfroReportId": rid, "existing": existing.get(rid, []), "url": url,
                      "discovered_in_current_indexes": rid in found, "http_status": fetched["status"]}
            if fetched["status"] != 200:
                state["missing_reports"].append(rid)
                result.update(status="unavailable", retrieved_at=fetched["retrieved_at"])
            else:
                result["provenance"] = fetched["provenance"]
                try:
                    result["proposed"] = parse_report(fetched["html"], rid)
                    result["status"] = "parsed"
                    fields = result["proposed"]["source_fields"]
                    result["flags"] = ["coordinates_unverified", "manual_review_required"]
                    result["flags"].extend("source_field_missing:" + key for key in result["proposed"]["source_missing_fields"])
                    for old in result["existing"]:
                        if fields.get("state", "").casefold() != old.get("state", "").casefold():
                            result["flags"].append("published_state_differs_from_existing")
                        if result["proposed"]["sightingClass"] != old.get("sightingClass"):
                            result["flags"].append("classification_changed")
                    result["flags"] = sorted(set(result["flags"]))
                except ReportUnavailable as error:
                    result.update(status="unavailable", source_unavailable_reason=str(error))
                    state["missing_reports"].append(rid)
                except ValueError as error:
                    # Preserve fetched HTML and queue a local parser review; never invent fields.
                    result.update(status="needs_parser_review", parse_error=str(error))
                    state["parse_failures"].append(rid)
            save(out / "reports" / f"{rid}.json", result)
            done_reports.add(rid)
            checkpoint()
            print(f"Reports {len(done_reports)}/{len(targets)}; report {rid}: {result['status']}", flush=True)
        state["status"] = "completed_with_review_items" if any(state[k] for k in ("parse_failures", "missing_reports", "missing_indexes")) else "completed"
    except (Exception, KeyboardInterrupt) as error:
        state.update(status="stopped", error={"type": type(error).__name__, "message": str(error)})
        if isinstance(error, HTTPError):
            state["error"].update(http_status=error.code, retry_after=error.headers.get("Retry-After"))
        raise
    finally:
        checkpoint()
        lock.close()
        print(f"Run directory: {out}", flush=True)


if __name__ == "__main__":
    main()
