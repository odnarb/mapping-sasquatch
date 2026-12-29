"""Recover ordinary PDF text spacing for stable layout-anchored fragments.

Alignment permits whitespace and ASCII hyphen differences only. Ambiguous or
unmatched paragraphs retain layout text. This never repairs words by guessing.
"""
from bisect import bisect_left
import json
from pathlib import Path
import re


def compact(text):
    positions = [i for i, char in enumerate(text) if not char.isspace() and char != "-"]
    return "".join(text[i] for i in positions), positions


class ReadableText:
    def __init__(self, root, units):
        self.units = {u["id"]: u for u in units}
        self.pages = {}
        self.paths = []
        self.last = {}
        self.cache = {}
        for unit in units:
            if unit["kind"] == "text":
                self.last[unit["part"], unit["page"]] = unit["id"]
        for part in ("part1", "part2"):
            path = f"data/analysis/bobbie-short-audit/source-text/{part}-pages.json"
            data = json.loads((root/path).read_text(encoding="utf-8"))
            self.paths.append(path)
            for page in data["pages"]:
                raw = page["text"]
                packed, positions = compact(raw)
                self.pages[part, page["physical_page"]] = raw, packed, positions

    def alignment(self, uid):
        if uid in self.cache:
            return self.cache[uid]
        unit = self.units[uid]
        layout = unit["text"]
        raw, raw_packed, raw_positions = self.pages[unit["part"], unit["page"]]
        folio_removed = False
        full_packed, _ = compact(layout)
        if full_packed not in raw_packed and self.last[unit["part"], unit["page"]] == uid:
            # Printed bottom folio can become part of the final layout paragraph.
            match = re.search(r"\s*" + str(unit["page"]) + r"$", layout)
            candidate = layout[:match.start()] if match else ""
            if match and candidate and compact(candidate)[0] in raw_packed:
                layout = candidate
                folio_removed = True
        packed, positions = compact(layout)
        start = raw_packed.find(packed) if packed else -1
        unique = start >= 0 and raw_packed.find(packed, start+1) < 0
        result = (layout, positions, start if unique else None, raw, raw_positions, folio_removed)
        self.cache[uid] = result
        return result

    def fragment(self, uid, a, b):
        layout, positions, match, raw, raw_positions, folio = self.alignment(uid)
        b = min(b, len(layout))
        if a >= b:
            return "", {"method": "layout_text", "margin_folio_removed": folio}
        if match is None:
            return layout[a:b], {"method": "layout_text", "margin_folio_removed": folio}
        left, right = bisect_left(positions, a), bisect_left(positions, b)
        if left == right:
            return layout[a:b], {"method": "layout_text", "margin_folio_removed": folio}
        raw_a, raw_b = raw_positions[match+left], raw_positions[match+right-1]+1
        text = raw[raw_a:raw_b]
        text = re.sub(r"(?<=\w)-\s*\n\s*(?=\w)", "", text)
        text = re.sub(r"\s+", " ", text).strip()
        return text, {"method": "ordinary_pdf_text_aligned_to_layout", "page_text_start_char": raw_a,
                      "page_text_end_char": raw_b, "margin_folio_removed": folio}


if __name__ == "__main__":
    from collections import Counter
    root = Path(__file__).resolve().parents[1]
    units = json.loads((root/"data/analysis/bobbie-short-rebuild/source-units.json").read_text(encoding="utf-8"))["units"]
    reader = ReadableText(root, units)
    stats = Counter()
    missed = []
    for unit in units:
        if unit["kind"] == "text":
            text, provenance = reader.fragment(unit["id"], 0, len(unit["text"]))
            stats[provenance["method"]] += 1
            if provenance["method"] == "layout_text":
                missed.append(unit["id"])
    print(dict(stats))
    print("Fallback units:", missed)
    print("Kamchatka:", reader.fragment("p1-0009-003", 0, len(reader.units["p1-0009-003"]["text"]))[0])
