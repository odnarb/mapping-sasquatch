"""Score exported blind reviews locally. Run once with one or two label files.

python scripts/vocal_agreement.py labels-FIRST.json [labels-SECOND.json]
Compare only the first presentation of each shared window across reviewers.
Window letters are trial-local. They are never matched by name across clips.
"""
import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path

QUESTIONS = ("voice", "kind", "repeat")


def read(path, folder):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    session = data["session"]
    if not re.fullmatch("[0-9a-f]{12}", session):
        raise ValueError("Invalid review session ID")
    with (folder/f"key-{session}.csv").open(encoding="utf8") as f:
        key = list(csv.DictReader(f))
    if len(data["answers"]) != len(key) or not key:
        raise ValueError("Incomplete or unmatched key")
    first, repeats = {}, []
    for r, a in zip(key, data["answers"]):
        if r["session"] != session or int(r["trial"]) != a["trial"]:
            raise ValueError("Trial order or session mismatch")
        token = (r["path"], r["channel"], r["start_s"], r["end_s"])
        duration = float(r["end_s"]) - float(r["start_s"])
        if any(not 0 <= m["start_s"] < m["end_s"] <= duration + .001 for m in a["marks"]):
            raise ValueError("Mark outside clip")
        if token in first:
            repeats.append((first[token], a))
        else:
            first[token] = a
    return first, repeats


def compare(pairs, tolerance=.05):
    """Descriptive agreement. Onsets matched 1:1 within tolerance in sorted order."""
    out = {"paired_windows":len(pairs)}
    for q in QUESTIONS:
        values = [(a[q], b[q]) for a,b in pairs if a[q] and b[q]]
        n = len(values)
        if not n:
            out[q] = {"n":0}
            continue
        a, b = map(Counter, zip(*values))
        chance = sum(a[k]*b[k] for k in a) / (n*n)
        actual = sum(i == j for i,j in values) / n
        out[q] = dict(n=n, agreement=round(actual, 3),
                      kappa=round((actual-chance)/(1-chance), 3) if chance < 1 else None)
    left = right = matches = 0
    for a,b in pairs:
        if not a["voice"] or not b["voice"]:
            continue
        x,y = [sorted(m["start_s"] for m in r["marks"] if m["unit"] != "?") for r in (a,b)]
        left += len(x)
        right += len(y)
        i = j = 0
        while i < len(x) and j < len(y):
            if abs(x[i]-y[j]) <= tolerance + 1e-9:
                matches += 1
                i += 1
                j += 1
            elif x[i] < y[j]:
                i += 1
            else:
                j += 1
    out["onsets"] = dict(tolerance_s=tolerance, marks=[left,right], matches=matches,
                         f1=round(2*matches/(left+right), 3) if left+right else None)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path, nargs="?")
    parser.add_argument("--keys", type=Path, default=Path("data/analysis/vocal/review"))
    parser.add_argument("--other-keys", type=Path, help="For a separately generated second review")
    args = parser.parse_args()
    first, repeated = read(args.first, args.keys)
    report = {"within_first":compare(repeated)}
    if args.second:
        if args.first.read_bytes() == args.second.read_bytes():
            parser.error("Supply independent responses, not two copies of one file.")
        second, repeated = read(args.second, args.other_keys or args.keys)
        report["within_second"] = compare(repeated)
        pairs = [(a, second[t]) for t,a in first.items() if t in second]
        report["between"] = compare(pairs)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
