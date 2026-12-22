"""Follow-up to vocal_edit_agreement. Read numeric edit features only.

Run python -B scripts/vocal_edit_continuity.py --local. Summarize continuity
of all six 20 ms-spaced pitch estimates spanning a 100 ms change, source
concentration and fixed-phase thinning. A reliable change in an algorithm's
output still need not reflect a true source movement.
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path

import vocal_edit_agreement as ve


def continuous(rows, side, key):
    values = [r[side][key] for r in rows]
    return all(v is not None for v in values) and all(
        abs(ve.cents(a, b)) <= 90 for a, b in zip(values, values[1:]))


def bucket(delta):
    d = abs(delta)
    if d < 75:
        return None
    if d < 300:
        return "75_to_300"
    if d < 600:
        return "300_to_600"
    if abs(d-1200) <= 100:
        return "near_octave"
    return "other_steep"


def dynamics(rows, key):
    records = []
    for i, a in enumerate(rows[:-5]):
        b = rows[i+5]
        if a["run"] != b["run"] or a["i"]+5 != b["i"]:
            continue
        if any(r[s][key] is None for r in (a, b) for s in ("a", "b")):
            continue
        delta = ve.cents(b["a"][key], a["a"][key])
        band = bucket(delta)
        if band is None:
            continue
        other = ve.cents(b["b"][key]*b["rate"], a["b"][key]*a["rate"])
        smooth = all(continuous(rows[i:i+6], s, key) for s in ("a", "b"))
        records.append(dict(i=a["i"], run=a["run"], band=band,
                            agree=abs(other-delta) <= 50, smooth=smooth))
    return records


def counts(rows):
    """Counts and number of distinct mapped runs, no independence claim."""
    match = [x for x in rows if x["agree"]]
    return dict(n=len(rows), agree=len(match), runs=len({r["run"] for r in rows}),
                agreeing_runs=len({r["run"] for r in match}))


def thin(rows, period):
    """Use fixed offsets, never choose a spacing based on its outcome."""
    return [counts([x for x in rows if x["i"] % period == j]) for j in range(period)]


def measure(rows, key):
    values = []
    for w in rows:
        x, y = w["a"][key], w["b"][key]
        if x is not None and y is not None:
            yes, _ = ve.distance(x, y, w["rate"])
            values.append(dict(i=w["i"], run=w["run"], agree=yes))
    return values


def summary(rows):
    out = dict(n=len(rows))
    for key in ("pitch80", "consensus", "lpc80"):
        measured = measure(rows, key)
        out[key] = dict(total=counts(measured), phases_100ms=thin(measured, 5))
        if key != "lpc80":
            dynamic = dynamics(rows, key)
            smooth = [x for x in dynamic if x["smooth"]]
            groups = defaultdict(list)
            for row in dynamic:
                groups[row["band"]].append(row)
            out[key]["changes"] = dict(total=counts(dynamic), smooth=counts(smooth),
                                       by_band={k: counts(v) for k, v in groups.items()},
                                       smooth_phases_200ms=thin(smooth, 10))
    combined = []
    for w in rows:
        pitch, poles = (measure([w], k) for k in ("consensus", "lpc80"))
        if pitch and pitch[0]["agree"] and poles:
            combined.append(poles[0])
    out["lpc_given_pitch_agreement"] = counts(combined)
    return out


def run():
    source = ve.DEST/"metrics.json"
    prior = json.loads(source.read_text(encoding="utf8"))
    if prior["hop_ms"] != 20 or prior["scripts"][Path(ve.__file__).name] != ve.digest(Path(ve.__file__)):
        raise ValueError("Incompatible edit measurements")
    rows = prior["frames"]
    groups = {r["query"] for r in rows}
    total = summary(rows)
    for key in ("pitch80", "consensus"):
        base = prior["total"]["dynamics"][key]
        check = total[key]["changes"]["total"]
        if check["n"] != base["both"] or check["agree"] != base["agree"]:
            raise ValueError("Failed to reproduce endpoint changes")
    report = dict(source_sha256=ve.digest(source), script_sha256=ve.digest(Path(__file__)),
                  total=total, by_query={q: summary([r for r in rows if r["query"] == q])
                                         for q in sorted(groups)},
                  omit_query={q: summary([r for r in rows if r["query"] != q]) for q in sorted(groups)},
                  scope="100 ms center spacing for 80 ms frames. 200 ms spacing for 180 ms "
                        "change support. Phases overlap each other. Reused materials can share "
                        "the same source even on different query clocks.")
    tmp = ve.DEST/"continuity.part"
    tmp.write_text(json.dumps(report, indent=1, allow_nan=False)+"\n", encoding="utf8")
    tmp.replace(ve.DEST/"continuity.json")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", required=True, action="store_true")
    parser.parse_args()
    result = run()["total"]
    print(result["pitch80"]["changes"])
    print(result["lpc_given_pitch_agreement"])
