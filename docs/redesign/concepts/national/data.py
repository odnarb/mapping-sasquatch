"""Build the national mockup's local BFRO snapshot. Run with python data.py."""
import html
import json
import re
from pathlib import Path


HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[3] / "public" / "bfro-reviewed"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
TITLE_PREFIX = re.compile(r"^(?:BFRO )?Report \d+:\s*")
TAG = re.compile(r"<[^>]*>")
# Omit previews with likely contact details, addresses or witness introductions.
# This is a local viewing aid, not a guarantee of anonymization.
SENSITIVE = re.compile(
    r"@|https?://|www\.|\b\d{5,}\b|\d{3}\D{1,3}\d{4}\b"
    r"|\b\d{1,5}\s+(?:[\w.-]+\s+){1,4}(?:street|st|rd|road|ave|avenue|lane|ln|court|ct|dr|drive|blvd)\b"
    r"|\b(?:names?|named|mr|mrs|ms|miss|phone|contact me|email|e-mail|call me|live at|gps)\b"
    r"|\b(?:i am|i'm|i’m|this is|friend|wife|husband|son|daughter|brother|sister|cousin|dad|"
    r"mother|father|uncle|aunt|mom|buddy|partner|employee|coworker)[,\s(]+(?-i:[A-Z][a-z]+)\b",
    re.IGNORECASE,
)


def plain(text):
    return " ".join(TAG.sub(" ", html.unescape(text or "")).split())


def preview(observation):
    text = plain(observation)
    if not text or SENSITIVE.search(text[:360]):
        return ""
    if len(text) <= 320:
        return text
    cut = text.rfind(" ", 0, 320)
    if cut < 1:
        return ""
    return text[:cut].rstrip(",;:") + "…"


def encounter_date(info):
    # Keep the reviewed precision rather than inferring dates from raw fields.
    value = info["value"]
    if not value:
        return ("Multiple dates" if info["precision"] == "multiple_incidents" else "Year unclear"), None
    components = [int(part) for part in value.split("-")]
    year = components[0]
    if info["precision"] == "year":
        return str(year), year
    month = MONTHS[components[1] - 1]
    if info["precision"] == "month":
        return f"{month} {year}", year
    if info["precision"] == "day":
        return f"{month} {components[2]}, {year}", year
    raise ValueError(f"Unexpected date precision: {info}")


def build():
    index = json.loads((SOURCE / "index.json").read_text(encoding="utf-8"))
    meta = index["metadata"]
    regions = {entry["code"]: entry["label"] for entry in meta["regions"]}
    reports = []
    ordered = sorted(index["reports"], key=lambda row: (row["reported_date"]["value"] or "", row["id"]), reverse=True)
    for row in ordered:
        rid = row["id"]
        current = row["status"] == "current"
        detail = json.loads((SOURCE / "reports" / f"{rid}.json").read_text(encoding="utf-8"))
        date, year = encounter_date(row["reported_date"])
        title = TITLE_PREFIX.sub("", plain(row["title"]))
        if rid == 12405:
            title = "Happy Camp resident reports multiple observations"
        reports.append({
            "id": rid,
            "title": title,
            "position": row["position"],
            "cls": row["classification"].removeprefix("Class "),
            "state": regions[row["region"]],
            "county": row["county"] or "",
            "date": date,
            "year": year,
            "url": row["source_url"] if current else "",
            "excerpt": preview(detail.get("observed")) if current and rid != 12405 else "",
        })
    assert len(reports) == len({row["id"] for row in reports}) == meta["total"]
    mapped = sum(row["position"] is not None for row in reports)
    assert mapped == meta["with_points"]
    payload = {"snapshot": meta["source_snapshot"], "reports": reports}
    blob = json.dumps(payload, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    (HERE / "reports.json").write_bytes((blob + "\n").encode("utf-8"))
    print(f'{payload["snapshot"]}: {len(reports)} reports, {mapped} mapped, '
          f'{len(reports) - mapped} list only, {sum(bool(row["excerpt"]) for row in reports)} excerpts')


if __name__ == "__main__":
    build()
