"""Find literal passage repetitions for manual review; never merge accounts."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def main():
    source = json.loads((ROOT / "data/analysis/bobbie-short-rebuild/source-units.json").read_text(encoding="utf-8"))
    units = [u for u in source["units"] if u["kind"] == "text"]
    inverted = defaultdict(list)
    sizes = {}
    for i, unit in enumerate(units):
        words = re.findall(r"\w+", unit["text"].casefold())
        phrases = {tuple(words[j:j+5]) for j in range(len(words)-4)}
        sizes[i] = len(phrases)
        if sizes[i] >= 25:
            for phrase in phrases:
                inverted[phrase].append(i)
    overlaps = Counter()
    for occurrences in inverted.values():
        if 2 <= len(occurrences) <= 10:
            for a, i in enumerate(occurrences):
                for j in occurrences[a+1:]:
                    if units[i]["part"] != units[j]["part"] or abs(units[i]["page"]-units[j]["page"]) >= 2:
                        overlaps[i, j] += 1
    results = []
    for (i, j), common in overlaps.items():
        containment = common / min(sizes[i], sizes[j])
        if common >= 20 and containment >= .22:
            results.append({"first_unit": units[i]["id"], "second_unit": units[j]["id"],
                            "common_five_word_sequences": common, "smaller_passage_containment": round(containment, 3),
                            "first_text": units[i]["text"], "second_text": units[j]["text"]})
    results.sort(key=lambda r: -r["common_five_word_sequences"])
    output = {"method": "Literal five-word phrase overlap; candidate related passages only, not event identity", "candidates": results}
    (ROOT/"data/analysis/bobbie-short-rebuild/repetition-candidates.json").write_text(json.dumps(output, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    for row in results:
        print(row["first_unit"], row["second_unit"], row["common_five_word_sequences"], row["smaller_passage_containment"], row["first_text"][:140])


if __name__ == "__main__":
    main()
