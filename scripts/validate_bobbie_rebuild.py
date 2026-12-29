"""Check rebuilt data against the concrete omissions and errors in the audit."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
BASE = "data/analysis/bobbie-short-rebuild"


def read(path):
    return json.loads((ROOT/path).read_text(encoding="utf-8"))


def packed(text):
    return "".join(re.findall(r"\w", text.casefold()))


def main():
    manifest = read(f"{BASE}/manifest.json")
    accounts = read(manifest["catalog_path"])["accounts"]
    images = read(f"{BASE}/images.json")
    context = read(f"{BASE}/context.json")
    checks = []

    def check(name, passed, evidence):
        checks.append({"check": name, "passed": bool(passed), "evidence": evidence})

    def select(part, needle, pages=None):
        return [a for a in accounts if a["source"]["part"] == part
                and (pages is None or set(pages) & set(a["source"]["physical_pages"]))
                and packed(needle) in packed(a["narrative"])]

    def ids(rows):
        return [a["id"] for a in rows]

    for part in ("part1", "part2"):
        audit = read(f"research/bobbie-short-{part}-audit.json")
        omission_categories = {"confirmed_omitted_account", "confirmed_partial_account_omission", "omitted_account", "omitted_account_body", "omitted_account_beginning", "omitted_account_context"}
        for finding in audit["findings"]:
            if finding["category"] not in omission_categories:
                continue
            witnesses = []
            for item in finding["evidence"]:
                quote = item.get("source_quote", item.get("quote"))
                matching = select(part, quote, [item["physical_page"]])
                witnesses.append({"quote": quote, "physical_page": item["physical_page"], "account_ids": ids(matching)})
            # Some finding evidence is commentary or citation; require recovery of
            # at least one distinctive account passage, and retain every result.
            check(f"{finding['id']}: recover {finding['title']}", any(x["account_ids"] for x in witnesses), witnesses)

    rows = select("part1", "Kamchatka", [9])
    check("Kamchatka location and late-1980s uncertainty", rows and all(
        a["location"]["state_province"] != "Idaho" and "kamchatka" in str(a["location"]).lower()
        and a["event_date"]["precision"] not in {"day", "month", "year"} for a in rows), ids(rows))
    rows = select("part1", "Silas Ironheart", [68, 83])
    check("Fort Totten retellings linked; January 2001 not event date", len(rows) >= 2 and len({a["account_group_id"] for a in rows}) == 1
          and all(a["event_date"]["year"] != 2001 for a in rows), ids(rows))
    rows = select("part1", "Brunner Bergmann", [66]) + select("part1", "Otto Martinez", [66]) + select("part1", "Horseshoe Meadow", [66])
    check("Numbered Paiute cases separated", len({a["id"] for a in rows}) >= 3, ids(rows))
    rows = [a for a in accounts if a["source"]["part"] == "part1" and set(a["source"]["physical_pages"]) & {92, 153, 154, 155, 156, 157}]
    check("Bibliography and illustrator credits excluded from accounts", not rows, ids(rows))
    rows = select("part1", "Ron Tribble", [103])
    check("Ron Tribble: February 27, 1966 separated from later military reports", rows and all(
        (a["event_date"]["year"], a["event_date"]["month"], a["event_date"]["day"]) == (1966, 2, 27) for a in rows), ids(rows))
    rows = select("part1", "The incident with Bigfoot was in 1978", [103, 104])
    check("Tim Rivas: 1978 account joined across old chunk boundary", rows and all(a["event_date"]["year"] == 1978 for a in rows), ids(rows))
    rows = select("part1", "864th engineer battalion", [104])
    check("Murf: November 1989 event rather than July 2007 report", rows and all(
        a["event_date"]["year"] == 1989 and a["event_date"]["month"] == 11 for a in rows), ids(rows))
    rows = select("part1", "Edwin Godoy", [115])
    check("Godoy: 1978 rather than 1998 posting", rows and all(a["event_date"]["year"] == 1978 for a in rows), ids(rows))
    rows = select("part1", "broad daylight in 2009", [126])
    check("McCrady: 2009 rather than 2011 submission", rows and all(a["event_date"]["year"] == 2009 for a in rows), ids(rows))
    rows = select("part1", "summer of 1991", [126])
    check("USAFA: summer 1991 rather than 1999 signature", rows and all(a["event_date"]["year"] == 1991 for a in rows), ids(rows))
    rows = select("part1", "Saddle Mountain", [118, 119])
    check("Neiss event placed in Oregon despite Washington affiliation heading", rows and all(a["location"]["state_province"] == "Oregon" for a in rows), ids(rows))
    rows = select("part1", "Coppola", [105, 106, 107])
    check("Coppola follow-up not made a new Michigan or North Carolina encounter", rows and all(
        a["event_date"]["year"] == 1984 and a["location"]["state_province"] == "Washington" for a in rows), ids(rows))
    rows = select("part2", "grandfather Horace", [9])
    check("Horace winter 1950 rather than Desert Storm 1990", rows and all(a["event_date"]["year"] == 1950 and a["event_date"]["month"] != 8 for a in rows), ids(rows))
    rows = select("part2", "Berry Creek", [124])
    check("Berry Creek not dated to Meriwether Lewis 1805", rows and all(a["event_date"]["year"] != 1805 for a in rows), ids(rows))
    rows = select("part2", "Drue M.", [348, 349])
    check("Drue trail tape: 2011 observations rather than 2012 report", rows and all(a["event_date"]["year"] == 2011 for a in rows), ids(rows))
    rows = select("part2", "South Kortright", [363])
    check("Brian farmhouse: unknown event year, October, New York / Delaware County", rows and all(
        a["event_date"]["year"] is None and a["event_date"]["month"] == 10
        and a["location"]["state_province"] == "New York" and a["location"]["county"] == "Delaware" for a in rows), ids(rows))
    rows = select("part2", "Sam's Old Bottom", [380])
    check("Sam's Old Bottom: June 1986, not forwarding in 2001", rows and all(a["event_date"]["year"] == 1986 and a["event_date"]["month"] == 6 for a in rows), ids(rows))
    rows = select("part2", "Wooley", [380])
    check("Wooley: deer season 1981, not 2010 conference", rows and all(a["event_date"]["year"] == 1981 for a in rows), ids(rows))
    rows = select("part2", "Garcia", [384])
    check("Garcia: approximate 1995 and forest, not later California residence", rows and all(
        a["event_date"]["year"] == 1995 and (a["event_date"]["qualifier"] or a["event_date"]["precision"] in {"circa", "approximate", "approximate_year"})
        and a["location"]["state_province"] != "California" and "gifford" in str(a["location"]).lower() for a in rows), ids(rows))
    rows = select("part2", "Jedney", [399])
    check("Jedney: fall 1998 in British Columbia, not Alaska Highway as state", rows and all(
        a["event_date"]["year"] == 1998 and a["location"]["state_province"] == "British Columbia" for a in rows), ids(rows))
    rows = [i for i in images if i["part"] == "part1" and i["physical_page"] == 152]
    check("Nevada image clipping transcribed and linked", rows and all(i["review"] == "visual" and i["account_id"] and i["transcription"]
          and "January 30, 1980" in i["transcription"] for i in rows), [{"unit": i["unit"], "account_id": i["account_id"]} for i in rows])
    rows = select("part2", "Thornton", [143])
    check("Thornton image-only casts: January 29, 1992, separate from 2000 display photo", rows and all(
        a["account_type"] == "evidence_only" and (a["event_date"]["year"], a["event_date"]["month"], a["event_date"]["day"]) == (1992, 1, 29)
        and any(f["method"] == "manual_image_transcription" for f in a["source"]["fragments"]) for a in rows), ids(rows))
    rows = [a for a in accounts if a["review_key"] in {"part1/nighthawk-brusseau", "part2b/brusseau-elliott-fight"}]
    check("Brusseau / Elliott 1944 fight retellings linked separately from Palmer Lake hearsay", len(rows) == 2 and len({a["account_group_id"] for a in rows}) == 1
          and all(a["event_date"]["year"] == 1944 for a in rows), ids(rows))
    rows = select("part1", "Boley", [148])
    check("Boley novel excerpt labeled fictional; diary setting not a real event date", rows and all(
        a["account_type"] == "fictional_example" and a["event_date"]["year"] is None for a in rows), ids(rows))
    check("All 51 source image resources visually reviewed", len(images) == 51 and all(i["review"] == "visual" for i in images), len(images))
    check("All 563 pages and 3419 units accounted for", manifest["counts"]["source_pages"] == 563 and manifest["counts"]["source_units"] == 3419
          and manifest["counts"]["unclassified_units"] == 0, manifest["counts"])
    check("Original 353-row catalog unchanged", hashlib.sha256((ROOT/manifest["legacy_catalog"]["path"]).read_bytes()).hexdigest() == manifest["legacy_catalog"]["sha256"], manifest["legacy_catalog"])
    forbidden = {"physical_description", "behaviors", "coordinates", "latitude", "longitude", "witness"}
    check("Legacy inferred metadata not copied", all(not forbidden & a.keys() for a in accounts), "Legacy measurements, labels and coordinates absent; source narratives preserved")
    report = {"schema_version": 1, "catalog_path": manifest["catalog_path"], "catalog_sha256": manifest["catalog_sha256"],
              "manifest_built_at": manifest["built_at"], "checks": checks,
              "passed": sum(c["passed"] for c in checks), "failed": sum(not c["passed"] for c in checks),
              "scope": "Targeted regressions for documented omissions and metadata contamination; not independent validation of witness claims or a complete semantic proof."}
    (ROOT/"research/bobbie-rebuild-validation.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps({"passed": report["passed"], "failed": report["failed"], "failures": [c for c in checks if not c["passed"]]}, ensure_ascii=False, indent=2))
    if report["failed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
