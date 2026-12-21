"""Measure existing mono screens on animal-labeled controls. No downloading.

Run python -B scripts/vocal_animal_controls.py from the repository root.
Inputs under data/references/controls/animals are optional by collection.
provenance.csv (ESC-50) and canids/provenance.csv require relative_path
(relative to animals), category, source_id and sha256. For ApeCalls use
apecalls/{metadata.csv,audio/} from the published archive. Keep originals,
attributions and the generated report private. See SOURCES for provenance.
"""
from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path

from vocal_scan import N, OUT, ROOT, SR, decode
from vocal_segments import analyze, label, rows, shortlist, stack_check


BASE = ROOT / "controls" / "animals"
DEST = OUT / "segments" / "animal_controls.json"
MANIFESTS = {"ESC-50": "provenance.csv", "canids": "canids/provenance.csv",
             "ApeCalls": "apecalls/metadata.csv"}
SOURCES = {
    "ESC-50": "Karol J. Piczak, ESC-50 (2015), CC BY-NC 3.0, ESC-10 subset CC BY 3.0. "
              "Individual Freesound credits and licenses in the local manifest. "
              "https://github.com/karolpiczak/ESC-50/blob/33c8ce9eb2cf0b1c2f8bcf322eb349b6be34dbb6/LICENSE",
    "canids": "CC0 source labels by dkaufman (256533) and betchkal (500646). Edited Ogg "
              "excerpts via https://github.com/OreCruncher/DynamicSurroundings/blob/"
              "76da37ae9cca488465fd29fe7b549338afe38dfd/CREDITS.md",
    "ApeCalls": "Rossi et al. (2026), doi:10.64898/2026.12.02.769195. S. Keenan, F. Levréro, "
                "M. Leroux and R. Salmi, CC BY 4.0. https://huggingface.co/datasets/apecalls/recordings",
}


def catalog(base):
    """Only read manifest-listed audio under the given private root."""
    seen = set()
    for dataset, manifest in MANIFESTS.items():
        path = base/manifest
        if not path.exists():
            continue
        path.resolve().relative_to(base.resolve())
        for r in rows(path):
            if dataset == "ApeCalls":
                category, source = r["species"], r["recording"]
                folder = path.parent
                audio = (folder/r["file_name"]).resolve()
                audio.relative_to((folder/"audio").resolve())
                if audio.suffix.lower() != ".flac":
                    raise ValueError("Expected a FLAC in the ApeCalls archive")
                start, duration = float(r["start_seconds"]), float(r["duration_seconds"])
                if not math.isfinite(start+duration) or start < 0 or duration <= 0:
                    raise ValueError("Invalid time in ApeCalls metadata")
                extra = dict(start_s=start, duration_s=duration, call=r["call"],
                             recorded_by=r["recorded_by"])
            else:
                category, source = r["category"], r["source_id"]
                audio = (base/r["relative_path"]).resolve()
                extra = {}
            key = audio.relative_to(base.resolve()).as_posix()
            if not source.strip() or not category.strip() or audio.suffix.lower() not in (
                    ".wav", ".ogg", ".flac"):
                raise ValueError("Invalid control row in "+manifest)
            digest = hashlib.sha256(audio.read_bytes()).hexdigest()
            if dataset != "ApeCalls" and digest != r["sha256"]:
                raise ValueError("Control checksum mismatch for "+key)
            if digest in seen:
                raise ValueError("Duplicate audio bytes at "+key)
            seen.add(digest)
            yield dict(dataset=dataset, path=key, category=category,
                       source_id=source, sha256=digest, **extra)


def measure_clip(key, y):
    """Apply the frozen mono criteria without using listener labels or field audio."""
    events, counts = analyze(y)
    label(events, key, [])
    stack = stack_check(key, y)
    return dict(samples=len(y), mid_4db=counts["mid"][1],
                high_only=len(events)-counts["mid"][1], queued=len(shortlist(events)),
                spectral40=len(counts["spectral40"]), frames=stack["frames"],
                periodic=stack["periodic"], stacked=stack["stacked"])


def summarize(records):
    """Report pooled frame counts separately from clip and source occurrence."""
    groups = defaultdict(list)
    for r in records:
        groups[r["source_id"]].append(r)
    counts = {k: sum(r[k] for r in records) for k in (
        "samples", "mid_4db", "high_only", "queued", "spectral40", "frames", "periodic", "stacked")}
    return dict(clips=len(records), sources=len(groups), seconds=counts["samples"]/SR,
                **counts, stack_pct=(round(100*counts["stacked"]/counts["frames"], 4)
                                    if counts["frames"] else None),
                clips_with_queue=sum(r["queued"] > 0 for r in records),
                clips_with_stack=sum(r["stacked"] > 0 for r in records),
                sources_with_queue=sum(any(r["queued"] > 0 for r in g) for g in groups.values()),
                sources_with_stack=sum(any(r["stacked"] > 0 for r in g) for g in groups.values()))


def collection(records):
    """Choose by source start, then path, independently of the detector results."""
    ordered = sorted(records, key=lambda x: (x.get("start_s", 0.), x["path"]))
    first = {}
    for r in ordered:
        first.setdefault(r["source_id"], r)
    return dict(all_clips=summarize(records), one_per_source=summarize(first.values()),
                representatives=[r["path"] for r in first.values()],
                categories={c: summarize([r for r in records if r["category"] == c])
                            for c in sorted({r["category"] for r in records})})


def run(base=BASE, dest=DEST):
    measured, skipped = defaultdict(list), []
    for r in catalog(base):
        try:
            y = decode(base/r["path"])
        except ValueError:
            # Avoid padding a short call into a new event. Other errors propagate.
            if r.get("duration_s", math.inf) >= N/SR:
                raise
            skipped.append(dict(**r, reason="Decode rejected clip labeled shorter than 64 ms"))
            continue
        measured[r["dataset"]].append(dict(**r, **measure_clip(r["path"], y)))
    if not measured:
        raise ValueError("No measurable animal control clips")
    result = dict(
        method="Analyze mono channel zero at 16 kHz. No other-channel or field replay filter. "
               "First eligible clip per recording ordered by source start, then path.",
        limits=[
            "Class tags describe clips, not the sound at a specific detection time. "
            "Other voices and background sounds may be present.",
            "Different source IDs need not imply different animals, settings or recordists.",
            "Frame totals weight longer material. Overlapping frames or clips are dependent.",
            "ESC-50 includes trimmed clips with potential class-dependent bandlimiting.",
            "Edited canids have only two source recordings. Wolf excerpts underwent 1.4x "
            "pitch-preserving speedup, level matching and reverb reduction.",
            "ApeCalls excerpts are peak-normalized. Multiple clips can share a recording.",
            "These descriptive checks cannot identify speech, species or the origin of a field sound.",
        ],
        sources={k: SOURCES[k] for k in measured}, skipped=skipped,
        collections={k: collection(v) for k, v in measured.items()},
        clips=[r for records in measured.values() for r in records])
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(result, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    return result


if __name__ == "__main__":
    report = run()
    for key, group in report["collections"].items():
        print(key, group["all_clips"])
    print("Excluded clips:", len(report["skipped"]))
