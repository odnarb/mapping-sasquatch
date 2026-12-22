"""Challenge the locked timing model with non-speech controls.

Run after vocal_anchor_fusion.py score, with the ESC-50 and edited canid
controls described by vocal_animal_controls.py. Original sources, licenses
and credits stay with those private files. See also the original synthetic
fixtures in vocal_segment_controls.py. No field or blind material is used.

A detected event is only an estimated time. Animal-labeled examples can
contain other sounds. Rates are not estimates of falsely recognized words.
"""
import json

import numpy as np

import vocal_anchor_fusion as f
from vocal_phrase_transfer import animal_files
from vocal_segment_controls import fixtures


def apply(x,models):
    """Exactly the same detector inputs and cutoffs as the frozen transfer."""
    events,t,z = f.features(x)
    for name,model in models.items():
        events[name] = sorted(time for value,time in f.ranking(t,z,model) if value>=model["cutoff"])
    return events


def summary(rows):
    duration = sum(row["seconds"] for row in rows)
    if duration <= 0:
        raise ValueError("Expected nonempty controls")
    result = dict(clips=len(rows),seconds=duration,sources=len({r["source"] for r in rows}),methods={})
    for name in f.NAMES:
        counts = np.array([len(r["events"][name]) for r in rows])
        rates = counts/np.array([r["seconds"] for r in rows])
        result["methods"][name] = dict(
            detections=int(counts.sum()),events_per_second=float(counts.sum()/duration),
            median_clip_rate=float(np.median(rates)),clips_with_events=int((counts>0).sum()),
            sources_with_events=len({r["source"] for r in rows if r["events"][name]}))
    return result


def run():
    lock = f.load_lock()
    models = lock["models"]
    synthetic = {}
    for name,x,centers in fixtures():
        if name.startswith(("nonspeech_","none_")):
            events = apply(x,models)
            synthetic[name] = {m: {k:v for k,v in f.a.score(centers,times).items() if k!="matches"}
                               for m,times in events.items()}
    controls = {"esc50":[],"canids":[]}
    for info,path in animal_files():
        x = f.r.decode(path).astype(float)
        controls[info["cohort"]].append(dict(source=info["source"],category=info["category"],
                                              seconds=len(x)/f.a.SR,events=apply(x,models)))
    # Use earlier held-out human timings without reopening annotations.
    saved = json.loads((f.OUT/"predictions.json").read_text(encoding="utf8"))
    seal = saved.pop("seal")
    if f.digest(saved)!=seal or saved["lock"]!=lock["lock"]:
        raise ValueError("Stored human predictions have changed")
    rows = f.inventory()
    controls["speech"] = [dict(source=key.split("/")[0],seconds=float(rows[key]["duration_s"]),
                                events=events) for key,events in saved["detections"]["original"].items()]
    result = dict(lock=lock["lock"],seal=seal,synthetic=synthetic,
                  cohorts={c:summary(values) for c,values in controls.items()},
                  limits="Exploratory. Calls may be genuine acoustic events. Animal file labels "
                         "are not interval labels or proof of absence of humans. The ten edited "
                         "canid clips share two sources. The timing detector cannot identify speech.")
    f.write_once("specificity.json",result)
    return result


if __name__ == "__main__":
    report = run()
    for group,panel in report["cohorts"].items():
        print(group,panel["clips"],panel["methods"]["combined"])
    for name,panel in report["synthetic"].items():
        print(name,panel["combined"])
