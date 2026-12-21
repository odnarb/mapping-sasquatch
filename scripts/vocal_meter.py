"""Measure how well clip length alone predicts annotated Sanskrit syllable counts.

From the checkout root, run python scripts/vocal_meter.py. To rebuild the
ignored five-column extract, pass --source path/to/metadata.csv from
https://huggingface.co/datasets/prathoshap/vagdhenu-data/raw/main/style_b/metadata.csv

Vāgdhenu by prathoshap, https://huggingface.co/datasets/prathoshap/vagdhenu-data
CC BY 4.0, https://creativecommons.org/licenses/by/4.0/
The extract omits transcripts and takes and normalizes duration to milliseconds.
One modern reciter. Clip times include pauses. No audio is read.
"""
import argparse
import csv
import hashlib
import io
import json
import math
from pathlib import Path
from statistics import median, quantiles
from typing import NamedTuple


EXTRACT = Path("data/references/controls/sanskrit/style_b.csv")
OUTPUT = Path("data/analysis/vocal/segments/meter.json")
SOURCE = "https://huggingface.co/datasets/prathoshap/vagdhenu-data/raw/main/style_b/metadata.csv"
SHA256 = "06a30931470c23dc598a0a3ce45525ad2d451fc5e104788b7db9556941b1897b"


class Clip(NamedTuple):
    file_name: str
    session: str
    n_syll: int
    duration: float
    meter: str

    @property
    def rate(self):
        return self.n_syll / self.duration


def read_clips(path):
    """Accept the original dataset CSV or the matching local projection."""
    clips, seen = [], set()
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not set(Clip._fields).issubset(reader.fieldnames or ()):
            raise ValueError("Missing required metadata columns")
        for row in reader:
            if None in row or any(row[key] is None for key in Clip._fields):
                raise ValueError(f"Malformed CSV row {reader.line_num}")
            clip = Clip(row["file_name"], row["session"], int(row["n_syll"]),
                        float(row["duration"]), row["meter"])
            if not clip.file_name.strip() or clip.file_name in seen or not clip.session.strip():
                raise ValueError(f"Missing identifier or duplicate clip on row {reader.line_num}")
            if clip.n_syll <= 0 or not math.isfinite(clip.duration) or clip.duration <= 0:
                raise ValueError(f"Invalid count or duration on row {reader.line_num}")
            seen.add(clip.file_name)
            clips.append(clip)
    return clips


def extract_bytes(clips):
    """Stable UTF-8 projection in source order, independent of input line endings."""
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(Clip._fields)
    for c in clips:
        writer.writerow([c.file_name, c.session, c.n_syll, f"{c.duration:.3f}", c.meter])
    return buf.getvalue().encode("utf-8")


def metrics(errors):
    return {
        "absolute_error_sum": sum(errors),
        "mae": round(sum(errors) / len(errors), 6),
        "median_absolute_error": median(errors),
        "exact": errors.count(0),
        "within_two": sum(e <= 2 for e in errors),
    }


def benchmark(clips):
    """Fit each baseline on other sessions only. Pool errors by clip."""
    sessions = sorted({c.session for c in clips})
    if len(sessions) < 2:
        raise ValueError("Need at least two session labels")
    folds, duration_errors, constant_errors = {}, [], []
    for held_out in sessions:
        train = [c for c in clips if c.session != held_out]
        test = [c for c in clips if c.session == held_out]
        rate = median(c.rate for c in train)
        count = math.floor(median(c.n_syll for c in train) + .5)
        by_time = [abs(math.floor(rate * c.duration + .5) - c.n_syll) for c in test]
        constant = [abs(count - c.n_syll) for c in test]
        folds[held_out] = {
            "clips": len(test), "train_median_rate": rate, "train_constant": count,
            "duration_only": metrics(by_time), "constant_count": metrics(constant),
        }
        duration_errors.extend(by_time)
        constant_errors.extend(constant)

    seconds = math.fsum(c.duration for c in clips)
    syllables = sum(c.n_syll for c in clips)
    return {
        "clips": len(clips), "sessions": len(sessions),
        "seconds": round(seconds, 3), "annotated_syllables": syllables,
        "missing_meter": sum(not c.meter for c in clips),
        "pooled_syllables_per_second": round(syllables / seconds, 6),
        "clip_rate_quartiles": [round(v, 6) for v in
                                quantiles((c.rate for c in clips), n=4, method="inclusive")],
        "duration_only": metrics(duration_errors), "constant_count": metrics(constant_errors),
        "held_out_sessions": folds,
    }


def run(source=None, extract=EXTRACT, output=OUTPUT):
    clips = read_clips(source or extract)
    data = extract_bytes(clips)
    if hashlib.sha256(data).hexdigest() != SHA256 or any(
            c.duration != round(c.duration, 3) for c in clips):
        raise ValueError("Metadata snapshot mismatch. Check the style_b source and row order.")
    report = {
        "source": SOURCE, "extract_sha256": SHA256,
        "credit": "Vāgdhenu by prathoshap, CC BY 4.0 https://creativecommons.org/licenses/by/4.0/",
        "scope": "One modern Sanskrit reciter. Whole-clip durations include pauses. Metadata only.",
        "method": "Hold out each session label. Fit median syllables per second and median "
                  "count on all other clips. Round predictions half up. Pool errors by clip.",
        **benchmark(clips),
    }
    if source:
        extract.parent.mkdir(parents=True, exist_ok=True)
        extract.write_bytes(data)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, help="Rebuild from the upstream style_b metadata CSV")
    args = parser.parse_args()
    try:
        result = run(args.source)
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(f"{exc}. Rebuild with --source using {SOURCE}")
    print(f"{OUTPUT} | {result['clips']} clips | duration MAE {result['duration_only']['mae']} "
          f"| constant MAE {result['constant_count']['mae']}")
