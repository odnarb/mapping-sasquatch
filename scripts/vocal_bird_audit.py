"""Recompute contrasts from public playback-trial counts. Standard library only.

Camille Coye & Mylène Dutour, Mobbing sequences of American wrens elicit
mobbing responses in European tits, Animal Behaviour (2025), CC BY 4.0.
https://doi.org/10.1016/j.anbehav.2024.12.006
https://ars.els-cdn.com/content/image/1-s2.0-S0003347224003610-mmc1.txt
https://creativecommons.org/licenses/by/4.0/

Changes: collapse rows by treatment and compute alternative table contrasts.
Run python -B scripts/vocal_bird_audit.py. To verify against the published
table, add --supplement path/to/1-s2.0-S0003347224003610-mmc1.txt.
No sound files, field data, hidden downloads or third-party code required.
"""
import argparse
from collections import Counter
import csv
from hashlib import sha256
from itertools import combinations
import json
from math import comb, log, prod
from pathlib import Path

PAPER = "https://doi.org/10.1016/j.anbehav.2024.12.006"
SUPPLEMENT = "https://ars.els-cdn.com/content/image/1-s2.0-S0003347224003610-mmc1.txt"
FIGURE = "https://ars.els-cdn.com/content/image/1-s2.0-S0003347224003610-gr2.jpg"
DEST = Path("data/analysis/vocal/bird_audit.json")
# Digest of sorted, tab-separated trials, without header, LF after every row.
# This is a fingerprint of the trial counts including joint outcomes, not a
# claim to have recovered the original byte stream or any trial identifiers.
CONTENT = "454f0b509b37b77193894e12ddcc5e3b9bacafe0c6ef8965f5b26425acd1b5a5"
COLS = ("trials", "approach", "wing", "both")
COUNTS = {
    "BN": (16, 0, 0, 0),
    "SONG": (16, 1, 0, 0),
    "GT-ID": (16, 10, 7, 7),
    "GT-D": (16, 8, 1, 1),
    "CW-ID": (16, 8, 3, 2),
    "CW-D": (16, 9, 0, 0),
}
CONTROLS = ("BN", "SONG")
SINGLES = ("GT-D", "CW-D")
PAIRS = ("GT-ID", "CW-ID")


def read_counts(lines):
    """Validate all three published columns, tolerating reordered rows."""
    reader = csv.reader(lines, delimiter="\t")
    if next(reader, None) != ["treatment", "approach", "wing"]:
        raise ValueError("Unexpected table header")
    rows = Counter()
    for fields in reader:
        if (len(fields) != 3 or fields[0] not in COUNTS or
                any(x not in {"0", "1"} for x in fields[1:])):
            raise ValueError("Unknown treatment or nonbinary response")
        rows[tuple(fields)] += 1
    packed = "".join(("\t".join(r)+"\n")*rows[r] for r in sorted(rows))
    if sha256(packed.encode("ascii")).hexdigest() != CONTENT:
        raise ValueError("Published outcome counts differ from this audit")
    result = {}
    for group in COUNTS:
        n00, n01, n10, n11 = [rows[group, x, y] for x in "01" for y in "01"]
        result[group] = (n00+n01+n10+n11, n10+n11, n01+n11, n11)
    if result != COUNTS:
        raise ValueError("Aggregate counts failed verification")
    return result


def check(events, sizes):
    if (len(events) != len(sizes) or len(sizes)<2 or
            any(type(k) is not int or type(n) is not int or n<1 or k<0 or k>n
                for k, n in zip(events, sizes))):
        raise ValueError("Invalid group counts")


def exact(events, sizes):
    """Probability-ordered Fisher exact test for binary outcomes in 2+ groups.

    Conditional on the event total and group sizes. Compare integer weights
    before division so equally likely tables are always included.
    """
    check(events, sizes)
    obs = prod(comb(n, x) for n, x in zip(sizes, events))
    total = sum(events)
    def visit(j, left, weight):
        if j == len(sizes)-1:
            v = weight*comb(sizes[j], left)
            return v if v <= obs else 0
        low = max(0, left-sum(sizes[j+1:]))
        high = min(left, sizes[j])
        return sum(visit(j+1, left-x, weight*comb(sizes[j], x))
                   for x in range(low, high+1))
    return visit(0, total, 1)/comb(sum(sizes), total)


def likelihood_ratio(events, sizes):
    """Binomial treatment model vs common probability, including boundary fits."""
    check(events, sizes)
    rate = sum(events)/sum(sizes)
    terms = ((y, n*q) for n, x in zip(sizes, events)
             for y, q in ((x, rate), (n-x, 1-rate)) if y)
    return 2*sum(y*log(y/e) for y, e in terms)


def contrast(groups, response="wing", test="exact"):
    """One tuple per group. Only explicitly grouped treatments are pooled."""
    flat = [item for g in groups for item in g]
    if (len(set(flat)) != len(flat) or set(flat)-set(COUNTS) or
            response not in COLS[1:] or test not in {"exact", "likelihood_ratio"}):
        raise ValueError("Invalid or overlapping treatments, response or test")
    events = [sum(COUNTS[x][COLS.index(response)] for x in g) for g in groups]
    sizes = [sum(COUNTS[x][0] for x in g) for g in groups]
    value = exact(events, sizes) if test == "exact" else likelihood_ratio(events, sizes)
    return {"groups": [list(g) for g in groups], "response": response,
            "events": events, "sizes": sizes, test: value}


def audit():
    arms = [(x,) for x in PAIRS+SINGLES]
    checks = {
        "approach_lrt_df4": contrast([*arms, CONTROLS], "approach", "likelihood_ratio"),
        "wing_lrt_df1": contrast(arms[:2], "wing", "likelihood_ratio"),
    }
    separate = {}
    for pair, single in zip(PAIRS, SINGLES):
        joins = CONTROLS+SINGLES
        alternatives = [contrast([(pair,), subset]) for n in range(1, len(joins)+1)
                        for subset in combinations(joins, n)]
        separate[pair] = {
            "matched_D_and_controls": contrast([(pair,), (single, *CONTROLS)]),
            "matched_D_only": contrast([(pair,), (single,)]),
            "controls_only": contrast([(pair,), CONTROLS]),
            "both_D_and_controls": contrast([(pair,), joins]),
            "three_groups": contrast([(pair,), (single,), CONTROLS]),
            "four_groups": contrast([(pair,), (single,), ("BN",), ("SONG",)]),
            "two_group_comparator_subsets": len(alternatives),
            "minimum_over_subsets_diagnostic": min(alternatives, key=lambda x: x["exact"]),
        }
    return {
        "paper": PAPER, "figure": FIGURE, "supplement": SUPPLEMENT,
        "credit": "Coye & Dutour (2025). CC BY 4.0. Trial counts collapsed by treatment.",
        "sorted_trial_sha256": CONTENT, "columns": list(COLS), "treatments": COUNTS,
        "likelihood_checks": checks, "separate": separate,
        "pooled_or_omnibus": {
            "both_sequences_vs_all_others": contrast([PAIRS, SINGLES+CONTROLS]),
            "five_groups": contrast([*arms, CONTROLS]),
            "six_groups": contrast([(k,) for k in COUNTS]),
        },
        "interpretation": [
            "All receivers were great tits. GT and CW denote playback source species.",
            "ID in the supplement is inferred to match FD in Fig. 2 by elimination,",
            "matching group counts and agreement of the two reported likelihood ratios.",
            "The three supplement columns do not explicitly define ID or identify soundtracks.",
            "Every exact number is an unadjusted conditional probability-ordered Fisher tail.",
            "Alternative groupings are sensitivity diagnostics. Minimums are bounds only.",
            "The article reports both separate wing tests below .001. The narrower claim for",
            "CW could not be reproduced under these tables. The original code was unavailable.",
            "A pooled or omnibus result answers a different question and is not a source-specific test.",
            "Only two CW tracks per call treatment, unmarked receivers and no reversed-order arm.",
            "No inference about order, syntax, receiver translation or field recordings.",
        ],
    }


def run(supplement=None):
    if supplement:
        with Path(supplement).open(encoding="utf-8-sig", newline="") as f:
            read_counts(f)
    report = audit()
    DEST.parent.mkdir(parents=True, exist_ok=True)
    DEST.write_text(json.dumps(report, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    for label, row in report["likelihood_checks"].items():
        print(label, round(row["likelihood_ratio"], 5))
    for name, rows in [*report["separate"].items(), ("pooled", report["pooled_or_omnibus"])]:
        for label, row in rows.items():
            if isinstance(row, dict):
                print(name, label, row["events"], row["sizes"], "p", "%.8g" % row["exact"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--supplement", type=Path)
    run(parser.parse_args().supplement)
