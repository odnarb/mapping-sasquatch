"""Audit text preservation, not incident recall, against both Bobbie Short PDFs.

Run extract_bobbie_short.py first with a Python environment containing pypdf.
This audit uses normalized five-word and ten-word matches as screening signals.
It never infers an event date/location or changes the source catalog.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "data/analysis/bobbie-short-audit"


def tokens(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    text = text.replace("\u00ad", "")
    text = re.sub(r"(?<=\w)-\s*\n\s*(?=\w)", "", text)
    return re.findall(r"[^\W_]+", text, re.UNICODE)


def grams(words, size):
    return (tuple(words[i:i + size]) for i in range(max(0, len(words) - size + 1)))


def token_mask(words, reference, size):
    covered = bytearray(len(words))
    for i, gram in enumerate(grams(words, size)):
        if gram in reference:
            covered[i:i + size] = b"\x01" * size
    return covered


def missing_runs(words, mask, minimum=25):
    result = []
    start = None
    for i, covered in enumerate([*mask, 1]):
        if not covered and start is None:
            start = i
        elif covered and start is not None:
            if i - start >= minimum:
                result.append({"token_start": start, "token_end_exclusive": i,
                               "token_count": i - start,
                               "normalized_excerpt": " ".join(words[start:min(i, start + 100)])})
            start = None
    return result


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def audit(root=ROOT):
    destination = root / "data/analysis/bobbie-short-audit"
    catalog_path = root / "data/Bobbie-Short-sightings-catalog.json"
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    parts, rows = [], []
    for part in ("part1", "part2"):
        extracted = json.loads((destination / f"source-text/{part}-pages.json").read_text(encoding="utf-8"))
        pdf_path = root / extracted["source"]
        if sha(pdf_path) != extracted["sha256"]:
            raise ValueError(f"Source PDF changed since extraction: {part}")
        records = [row for row in catalog if row["source"]["pdf"] == part]
        record_words = {row["id"]: tokens(row["narrative"]) for row in records}
        catalog_grams = {size: {gram for words in record_words.values() for gram in grams(words, size)}
                         for size in (5, 10)}
        page_words = {}
        pages = []
        for page in extracted["pages"]:
            number = page["physical_page"]
            # Extracted text places the printed page number before the body.
            text = re.sub(rf"^\s*{number}\b\s*", "", page["text"], count=1)
            words = tokens(text)
            page_words[number] = words
            masks = {size: token_mask(words, catalog_grams[size], size) for size in (5, 10)}
            referenced = [r["id"] for r in records
                          if r["source"]["page_start"] <= number <= r["source"]["page_end"]]
            pages.append({
                "physical_page": number, "source_token_count": len(words),
                "referencing_records": referenced,
                "tokens_in_matching_5grams": sum(masks[5]),
                "tokens_in_matching_10grams": sum(masks[10]),
                "match_5gram_percent": round(100 * sum(masks[5]) / len(words), 3) if words else None,
                "match_10gram_percent": round(100 * sum(masks[10]) / len(words), 3) if words else None,
                "candidate_missing_runs": missing_runs(words, masks[5]),
            })
        for row in records:
            words = record_words[row["id"]]
            start, end = row["source"]["page_start"], row["source"]["page_end"]
            source_words = [word for number in range(start, end + 1) for word in page_words.get(number, [])]
            source_grams = set(grams(source_words, 5))
            match = token_mask(words, source_grams, 5)
            rows.append({"id": row["id"], "pdf": part, "page_start": start, "page_end": end,
                         "narrative_tokens": len(words), "tokens_matching_declared_pages": sum(match),
                         "declared_page_match_percent": round(100 * sum(match) / len(words), 3) if words else None})
        total = sum(page["source_token_count"] for page in pages)
        parts.append({
            "pdf": part, "source_path": extracted["source"], "sha256": extracted["sha256"],
            "page_count": extracted["page_count"], "catalog_rows": len(records),
            "source_tokens": total,
            "tokens_in_matching_5grams": sum(p["tokens_in_matching_5grams"] for p in pages),
            "tokens_in_matching_10grams": sum(p["tokens_in_matching_10grams"] for p in pages),
            "text_match_5gram_percent": round(100 * sum(p["tokens_in_matching_5grams"] for p in pages) / total, 3),
            "text_match_10gram_percent": round(100 * sum(p["tokens_in_matching_10grams"] for p in pages) / total, 3),
            "pages_without_catalog_reference": [p["physical_page"] for p in pages if not p["referencing_records"]],
            "pages_with_candidate_missing_runs": [p["physical_page"] for p in pages if p["candidate_missing_runs"]],
            "pages": pages,
        })
    result = {
        "audit_date": "2026-10-08", "catalog_path": catalog_path.relative_to(root).as_posix(),
        "catalog_sha256": sha(catalog_path), "catalog_rows": len(catalog),
        "method": "Normalize case, Unicode compatibility forms, soft hyphens, line-end hyphenation and punctuation; mark source tokens participating in exact 5/10-word matches anywhere in same-part catalog narratives. Screen unmatched runs of at least25tokens. Separately match every narrative to its declared PDF page range.",
        "limitations": [
            "Text-match percentages are not the percentage of sightings captured, nor a measure of factual accuracy.",
            "Repeated phrases may match a different occurrence; PDF extraction, hyphenation, page headers and reading order can cause false gaps.",
            "A referenced page is not necessarily fully represented. Front matter, illustrations and bibliography are not sighting reports.",
            "Only extractable PDF text is measured. Image-only captions or newspaper clippings are outside the token denominator.",
            "Missing-run candidates require source context review before being called omitted accounts.",
        ],
        "parts": parts, "records": rows,
    }
    destination.mkdir(parents=True, exist_ok=True)
    (destination / "coverage.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"catalog_rows": len(catalog), "parts": [{k: v for k, v in p.items() if k != 'pages'} for p in parts]}, indent=2))
    return result


if __name__ == "__main__":
    audit()
