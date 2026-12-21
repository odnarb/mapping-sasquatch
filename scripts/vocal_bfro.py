"""Find possible speech-recording leads in a local BFRO reports directory.

Run with --reports PATH for a separate reviewed or refresh archive. This is a
text triage queue. A match does not establish that a clip exists or that it
captures the reported event. No network, excerpts, names or locations.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/analysis/vocal/bfro-leads.json"
SECTIONS = ("title", "observed", "also_noticed", "follow_up", "other_stories")
PRIORITY = ("review_capture", "other_recording", "secondhand",
            "comparison_or_failed", "mention_only")
SPEECH = re.compile(
    r"\b(?:sam(?:u|a)?ra[iy]|samuria|chatter(?:ing|ed)?|[gj]ibber(?:ish|ing|ed)?|"
    r"[gj]abber(?:ing|ed)?|speech|mumbl(?:ing|e[ds]?)|language|babbl(?:e[ds]?|ing)|"
    r"murmur(?:ing|ed)?|dialect|unintelligible|garbled (?:words|voices?)|"
    r"talking (?:sessions?|to (?:one an|each )other)|voices|syllables?|"
    r"(?:strange|unusual|human[- ]like|deep|muffled) voice|"
    r"(?:talking|speaking) (?:in |but )|(?:whispering|garbled) sounds?)\b", re.I)
CAPTURE = re.compile(
    r"\b(?:record(?:ed|ings?)|(?:managed|able|tried|failed|unable|unsuccessfully|try) to record|"
    r"(?:i|we|did|could(?:n['â€™]t| not)|did(?:n['â€™]t| not)) record|"
    r"audio|sound clip|sound file|mp3|wav|taped|on tape|caught on (?:video|camera))\b", re.I)
COMPARISON = re.compile(
    r"\b(?:sierra (?:sounds?|nevada)|bfro(?:\.net| web ?site| site)|(?:your|this|the) (?:web ?site|site|sight)|"
    r"on(?:line| the internet)|listen(?:ed|ing) to|heard (?:a|the) recordings?|"
    r"documentary|on TV|tv show|your recording|similar to the recording|as if someone were playing|"
    r"own voices|would love to hear|tried to record|failed to record|"
    r"(?:could(?:n['â€™]t| not)|did(?:n['â€™]t| not)|unable to|unsuccessfully to|try to) record|"
    r"no recordings?|not recorded|too quiet to be recorded|erased|deleted)\b", re.I)
OTHER = re.compile(r"\b(?:heard (?:it|this) before and recorded|record(?:ed)? something similar|"
                   r"recorded (?:elsewhere|at another)|on a previous trip)\b", re.I)
BIO = re.compile(r"\bAbout (?:the )?BFRO (?:Field )?Investigator", re.I)


def classify(report):
    """Use only cues in the same field, dropping templated investigator bios."""
    item = report.get("proposed") or report
    fields = item.get("source_fields") or {}
    hits = []
    for section in SECTIONS:
        raw = item.get(section) or fields.get(section)
        if not isinstance(raw, str):
            continue
        text = " ".join(BIO.split(raw, 1)[0].split())
        cues = list(SPEECH.finditer(text))
        if not cues:
            continue
        hits.append((PRIORITY.index("mention_only"), None, section))
        for m in CAPTURE.finditer(text):
            gap = min(max(0, c.start() - m.end(), m.start() - c.end()) for c in cues)
            if gap > 160:
                continue
            context = text[max(0, m.start() - 110):m.end() + 110]
            if OTHER.search(context):
                kind = "other_recording"
            elif COMPARISON.search(context):
                kind = "comparison_or_failed"
            elif section == "other_stories":
                kind = "secondhand"
            else:
                kind = "review_capture"
            hits.append((PRIORITY.index(kind), gap, section))
    if not hits:
        return None
    rank, gap, section = min(hits)
    return {"queue": PRIORITY[rank], "section": section, "gap_chars": gap}


def scan(folder):
    rows = []
    count = 0
    skipped = 0
    for path in folder.glob("*.json"):
        if not path.stem.isascii() or not path.stem.isdigit():
            continue
        record = json.loads(path.read_text(encoding="utf-8-sig"))
        number = int(path.stem)
        if str(record.get("id", record.get("bfroReportId"))) != str(number):
            raise ValueError(f"Report ID mismatch in {path.name}")
        if record.get("status") not in (None, "current", "parsed"):
            skipped += 1
            continue
        count += 1
        hit = classify(record)
        if hit:
            rows.append({"id": number, **hit,
                         "url": f"https://www.bfro.net/GDB/show_report.asp?id={number}"})
    if not count:
        raise ValueError("No current numbered reports. Pass --reports PATH to local BFRO report JSONs.")
    rows.sort(key=lambda row: (PRIORITY.index(row["queue"]), row["gap_chars"], row["id"]))
    return {"scanned": count, "skipped_noncurrent": skipped,
            "counts": dict(Counter(row["queue"] for row in rows)), "leads": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reports", "--source", type=Path, default=ROOT / "public/bfro-reviewed/reports")
    args = parser.parse_args()
    try:
        result = scan(args.reports)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"{result['scanned']} reports scanned, {result['skipped_noncurrent']} skipped")
    print(result["counts"], OUT.name)


if __name__ == "__main__":
    main()
