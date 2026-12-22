"""How often does the frozen matcher fire on pages and animal-labeled audio?

Run python -B scripts/vocal_phrase_transfer.py after the synthetic benchmark's
development step and vocal_absence.py. Use original files described there.
Old Massett Haida, Indigenous Storybooks, CC BY-NC-SA 3.0, credits and source:
https://indigenousstorybooks.ca/stories/hdn/
https://github.com/global-asp/isb-audio/tree/350149eec8a2ececac2c257618d5b6cb1d55cde8/hdn
Animal controls and individual licenses as in vocal_animal_controls.py.

Within-reader comparison only. The opening is a timing proxy from earlier
work. Printed absence is also approximate. A high score in background audio
is a false-alarm stress check. This never tests a Haida/Sierra relationship
or reads any alleged Sasquatch audio. Keep all outputs private.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np

import vocal_absence as absence
import vocal_phrase_bench as bench
from vocal_phrase_bench import vp

OUT = bench.BASE / "transfer"
ANIMALS = vp.ROOT / "controls" / "animals"
LOCK = "adee6f6f1295774a1bec0ebe328f41c8e85c3ac1f91561ddcbeb5111c5d912fa"
METHODS = ("rank_contrast", "adjusted_broad_rank_contrast", *bench.BASELINES,
           *bench.ORDERLESS.values(), "nuisance_only")
HOP = vp.FRAME*vp.STEP
WIDTH = vp.FRAME*vp.WIDTH
LENGTH = bench.LENGTH
TICKS = WIDTH//HOP
TEMPLATES = absence.GALLERY[:3]


def reader_files():
    """Reuse the earlier test labels and exact file manifest, never a new reader."""
    saved = json.loads(absence.DEST.read_text(encoding="utf8"))
    if (tuple(saved["gallery"]) != absence.GALLERY
            or tuple(saved["calibration"]) != absence.CALIBRATE):
        raise ValueError("Earlier comparison split has changed")
    for story in ("0002", *absence.STORIES):
        folder = vp.BASE/"hdn" if story == "0002" else absence.NEG/story
        ids = TEMPLATES+absence.CALIBRATE+absence.LATER if story == "0002" else range(2, 12)
        for i in ids:
            key = f"{story}/{i:02d}"
            path = folder/f"{i:02d}.mp3"
            sha = hashlib.sha256(path.read_bytes()).hexdigest()
            if sha != saved["sha256"][key]:
                raise ValueError(f"Source mismatch for {key}")
            role = "printed_absence"
            if story == "0002":
                role = ("anchor" if i in TEMPLATES else
                        "opening" if i in absence.CALIBRATE else "later")
            yield dict(key=key, cohort=role, source=story, sha256=sha), path


def animal_files():
    """Use only the two predeclared manifest cohorts."""
    for cohort, name in (("esc50", "provenance.csv"), ("canids", "canids/provenance.csv")):
        with (ANIMALS/name).open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                path = (ANIMALS/row["relative_path"]).resolve()
                path.relative_to(ANIMALS.resolve())
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                if digest != row["sha256"] or not row["source_id"].strip():
                    raise ValueError("Missing source or changed animal control")
                yield dict(key=row["relative_path"], cohort=cohort, source=row["source_id"],
                           category=row["category"], sha256=digest), path


def extent(y, reader):
    """Use active speech or the natural file interval for animal controls.

    A short active region receives only original trailing context. No zero
    padding, repetition, clipping of loud events or time normalization.
    """
    if reader:
        positions, _ = vp.features(y)
        onset = int(positions[0]*vp.FRAME)
        active = int((positions[-1]-positions[0])*vp.FRAME+WIDTH)
    else:
        onset = 0
        active = len(y)//HOP*HOP
    span = y[onset:onset+max(active, LENGTH)]
    if len(span) < LENGTH:
        raise ValueError("Less than a full crop of original context")
    return np.asarray(span, float), onset, active


def grid(n, backward=False):
    """Mirror the exact same raw search windows when reversing a span."""
    if n < LENGTH or n % HOP:
        raise ValueError("Expected a full search span on the 100 ms grid")
    last = (n-LENGTH)//HOP
    offsets = np.unique(np.r_[np.arange(0, last+1, TICKS), last])
    return last-offsets[::-1] if backward else offsets


def references(spans):
    """Use the three original openings at zero, without a synthetic pre-roll."""
    clips = np.stack([s[:LENGTH] for s in spans])
    if len(clips) != 3:
        raise ValueError("Need three opening references")
    windows = bench.windows(bench.normalize(clips))
    # The benchmark reads its references from slot four. Supply the
    # same opening vector there without altering any probe position.
    return {name: np.repeat(windows[name][:, :1], len(bench.STARTS), 1)
            for name in bench.FEATURES}


def scores(clips, anchors, selection):
    """Evaluate independent clips, adding no new observations to the output."""
    n = len(clips)
    if not n:
        raise ValueError("No clips supplied")
    # The original vectorized scorer reshapes in batches of five. Replicas
    # only complete the batch and are removed before any analysis.
    x = np.asarray(clips)[np.minimum(np.arange(n+(-n)%5), n-1)]
    features = bench.windows(bench.normalize(x))
    raw = bench.compare(features, anchors)
    raw["nuisance"] = features["nuisance"].reshape(-1, 5, 5)
    group = {key: {"raw": a} for key, a in raw.items()}
    bench.extend(group, selection)
    return {key: group[key]["raw"].reshape(len(x), -1)[:n] for key in METHODS}


def merge(starts):
    """Count disjoint runs of touching/overlapping 0.8 s detections."""
    ordered = np.unique(starts)
    if not len(ordered):
        return 0
    return int(1+(np.diff(ordered) > TICKS).sum())


def decisions(costs, starts, cutoff):
    """Count opportunities, never treat overlapping windows as independent."""
    accepted = costs <= cutoff
    result = dict(first=bool(accepted[0].any()), anywhere=bool(accepted.any()),
                  accepted_crops=int(accepted.any(1).sum()))
    if costs.shape[1] == 1:
        return result  # nuisance-only baseline has no localization
    locations = starts[:, None]+np.arange(len(bench.STARTS))
    accepted_starts = np.unique(locations[accepted])
    winners = np.unique(locations[np.isclose(costs, costs.min(), rtol=0., atol=1e-9)])
    best = int(winners[0]) if len(winners) == 1 and result["anywhere"] else None
    return dict(**result, accepted_starts=accepted_starts.tolist(),
                merged=merge(accepted_starts), best_tick=best, best_cost=float(costs.min()))


def measure(span, anchors, selection, backward=False):
    starts = grid(len(span), backward)
    audio = span[::-1] if backward else span
    clips = np.stack([audio[t*HOP:t*HOP+LENGTH] for t in starts])
    usable = np.mean(clips*clips, axis=1) > 1e-12
    costs = scores(clips[usable], anchors, selection) if usable.any() else {}
    result = dict(crops=len(starts), abstained=int((~usable).sum()), methods={})
    for method in METHODS:
        width = 1 if method == "nuisance_only" else len(bench.STARTS)
        # Digital silence is an abstention. Use a finite sentinel so a
        # fully silent page still receives a deterministic no-hit count.
        values = np.full((len(starts), width), 1e20)
        if usable.any():
            values[usable] = costs[method]
        cut = selection["selection"][method]["cutoff"]
        result["methods"][method] = decisions(values, starts, cut)
    return result


def summarize(rows, direction):
    if not rows:
        raise ValueError("Empty cohort")
    seconds = sum(r["samples"] for r in rows)/vp.SR
    cohort = dict(clips=len(rows), sources=len(set(r["source"] for r in rows)),
                  seconds=seconds, short=sum(r["active"] < LENGTH for r in rows),
                  nominal_starts=sum((r["samples"]-WIDTH)//HOP+1 for r in rows),
                  crops=sum(r[direction]["crops"] for r in rows),
                  abstained=sum(r[direction]["abstained"] for r in rows), methods={})
    for name in METHODS:
        calls = [r[direction]["methods"][name] for r in rows]
        counts = {k: sum(d[k] for d in calls) for k in ("first", "anywhere", "accepted_crops")}
        counts["sources_with_hit"] = len(set(r["source"] for r, c in zip(rows, calls) if c["anywhere"]))
        if name != "nuisance_only":
            offsets = [d["best_tick"] for d in calls if d["best_tick"] is not None]
            counts.update(opening=sum(v <= 2 for v in offsets), later=sum(v > 2 for v in offsets),
                          merged=sum(d["merged"] for d in calls),
                          accepted_starts=sum(len(d["accepted_starts"]) for d in calls))
            counts["merged_per_min"] = counts["merged"]*60/seconds
        cohort["methods"][name] = counts
    return cohort


def groups(rows):
    cohorts = {c: [r for r in rows if r["cohort"] == c] for c in
               ("opening", "later", "printed_absence", "esc50", "canids")}
    speech = cohorts["opening"]+cohorts["later"]
    printed = vp.LABELS["hdn_print"]
    cohorts["opening_print"] = [r for r in speech if int(r["key"][-2:]) not in printed]
    cohorts["later_print"] = [r for r in speech if int(r["key"][-2:]) in printed]
    cohorts["short_absence"] = [r for r in cohorts["printed_absence"] if r["active"] < LENGTH]
    cohorts["long_absence"] = [r for r in cohorts["printed_absence"] if r["active"] >= LENGTH]
    for source in absence.STORIES:
        cohorts[source] = [r for r in cohorts["printed_absence"] if r["source"] == source]
    return cohorts


def analyze(replication=False):
    selection = bench.load_lock(bench.BASE/"develop"/"selection.json", bench.code_digest())
    if not replication and selection["selection_sha256"] != LOCK:
        raise ValueError("Different development lock. Use --replication for a separate output.")
    if (selection["original"], selection["method"]) != METHODS[:2]:
        raise ValueError("New development data selected a different detector.")
    files = [*reader_files(), *animal_files()]
    if len(set(m["sha256"] for m, _ in files)) != len(files):
        raise ValueError("Duplicate input file")
    refs = [extent(vp.decode(p), True)[0] for m, p in files if m["cohort"] == "anchor"]
    anchors = references(refs)
    rows = []
    for info, path in files:
        role = info["cohort"]
        if role == "anchor":
            continue
        y = vp.decode(path)
        span, onset, active = extent(y, role not in ("esc50", "canids"))
        rows.append(dict(**info, onset=onset, active=active, samples=len(span),
                         max_template_r=max(bench.max_corr(x[:WIDTH], y) for x in refs),
                         forward=measure(span, anchors, selection),
                         reverse=measure(span, anchors, selection, True)))
    reports = {k: {d: summarize(v, d) for d in ("forward", "reverse")}
               for k, v in groups(rows).items()}
    result = dict(selection_sha256=selection["selection_sha256"], bench_sha256=bench.code_digest(),
                  source_sha256=hashlib.sha256(Path(__file__).read_text(encoding="utf8").encode()).hexdigest(),
                  reference_files=[m for m, p in files if m["cohort"] == "anchor"],
                  max_template_r=max(r["max_template_r"] for r in rows),
                  copy_flags=[r["key"] for r in rows if r["max_template_r"] > bench.COPY_LIMIT],
                  summaries=reports, rows=rows,
                  limits="Earlier same-reader labels reused. Printed absence, approximate position "
                         "and animal tags are imperfect proxies. Detection clusters are descriptive. "
                         "Stories, recordings, overlapping starts and reversal pairs are dependent. "
                         "No correspondence with any field recording or other language is tested.")
    folder = OUT/"replication" if replication else OUT
    folder.mkdir(parents=True, exist_ok=True)
    (folder/"report.json").write_text(json.dumps(result, indent=2, allow_nan=False)+"\n", encoding="utf8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replication", action="store_true")
    report = analyze(parser.parse_args().replication)
    for group, panel in report["summaries"].items():
        print(group, panel["forward"]["clips"])
        for name in METHODS[:2]:
            print(name, panel["forward"]["methods"][name], "reversed anywhere",
                  panel["reverse"]["methods"][name]["anywhere"])
