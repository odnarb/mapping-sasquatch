"""Measure local recordings and make a blinded-listening queue. Run from repo root.

python scripts/vocal_scan.py
python scripts/vocal_scan.py --extra field/sessionID/clip.wav
Requires Python 3.10+, numpy, ffmpeg and ffprobe. Never infers species or words.
"""
import argparse
import csv
import hashlib
import json
import platform
import subprocess
from pathlib import Path

import numpy as np

ROOT = Path("data/references")
OUT = Path("data/analysis/vocal")
SR, N, HOP = 16000, 1024, 160
FFT = 2 * N
HANN = np.hanning(N).astype("f")
TAPER_AC = np.correlate(HANN, HANN, "full")[N - 1:]
FREQ = np.fft.rfftfreq(FFT, 1 / SR)
BAND = (FREQ >= 80) & (FREQ <= 4800)
LAGS = np.arange(20, 321)  # 800 to 50 Hz
FIELDS = ("center_s", "rms_dbfs", "peak_hz", "period_hz", "ac", "stack", "burst")


def catalog(root):
    """Roles describe editorial context only. Additional field recordings are opt-in."""
    for volume in (1, 2):
        folder = root / f"BigfootRecordings_Vol{volume}"
        for path in sorted(folder.glob("*")):
            if path.suffix.lower() not in (".wav", ".mp3"):
                continue
            track = int(path.name[:2])
            if (volume == 2 and track == 10) or (volume == 1 and track == 6):
                continue
            role = "comparison"
            if (volume, track) in {(1, 4), (2, 5), (2, 9)}:
                role = "target"
            elif path.suffix.lower() == ".wav":
                role = "alternate"
            elif track == 1 or (volume == 2 and track <= 4):
                role = "mixed"
            yield f"v{volume}_{track:02d}_{path.suffix[1:]}", path, role
    for i, path in enumerate(sorted(root.glob("sierra_samurai*.mp3")), 1):
        yield f"cut_{i}", path, "alternate"


def decode(path, channel=0):
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-nostdin", "-xerror", "-i", str(path),
                                   "-map", "0:a:0", "-af", f"pan=mono|c0=c{int(channel)}", "-ar", str(SR),
                                   "-f", "f32le", "pipe:1"])
    y = np.frombuffer(raw, dtype="<f4")
    if len(y) < N or not np.isfinite(y).all():
        raise ValueError(f"Bad or shorter than 64 ms: {path}")
    return y


def octaves(mag, pitch):
    """Three simultaneous peaks consistent with one periodic source, 1x/2x/4x."""
    keep = pitch > 0
    strong = mag[:, BAND].max(axis=1) * 10 ** (-24 / 20)
    for multiple in (1, 2, 4):
        target = pitch * multiple
        tolerance = np.maximum(16, .02 * target)
        select = np.abs(FREQ[None, :] - target[:, None]) <= tolerance[:, None]
        keep &= (select & (mag >= strong[:, None])).any(axis=1)
    return keep


def metrics(block):
    db = 10 * np.log10(np.mean(block ** 2, axis=1) + 1e-12)
    tapered = (block - block.mean(axis=1, keepdims=True)) * HANN
    mag = np.abs(np.fft.rfft(tapered, FFT))
    ac = np.fft.irfft(mag ** 2)[:, :LAGS[-1] + 2]
    ac /= np.maximum(ac[:, :1], 1e-12)
    ac *= TAPER_AC[0] / TAPER_AC[:ac.shape[1]]
    # Prefer the first strong local maximum over multiples of the period.
    candidates = ac[:, LAGS]
    valid = (candidates >= ac[:, LAGS - 1]) & (candidates > ac[:, LAGS + 1])
    candidates = np.where(valid, candidates, 0)
    first = (candidates >= .90 * candidates.max(axis=1, keepdims=True)).argmax(axis=1)
    score = candidates[np.arange(len(db)), first]
    pitch = np.where((score >= .60) & (db > -75), SR / LAGS[first], 0)
    peak = FREQ[BAND][mag[:, BAND].argmax(axis=1)]
    maxima = np.zeros_like(mag)
    mid = mag[:, 1:-1]
    maxima[:, 1:-1] = np.where((mid > mag[:, :-2]) & (mid >= mag[:, 2:]), mid, 0)
    stack = octaves(maxima, pitch)
    return np.column_stack((db, np.where(db > -75, peak, 0), pitch, score, stack))


def bursts(db, gap=9, prominence=4):
    """Local maxima in smoothed dB. A burst may be a knock, breath or anything else."""
    d = np.convolve(np.pad(db, 2, mode="edge"), np.ones(5) / 5, "valid")
    v = np.lib.stride_tricks.sliding_window_view(np.pad(d, 10, mode="edge"), 21)
    depth = d - np.maximum(v[:, :10].min(1), v[:, 11:].min(1))
    indices = np.flatnonzero((d >= max(-75., np.percentile(db, 20) + 6)) &
                             (d > v[:, 9]) & (d >= v[:, 11]) & (depth >= prominence))
    marked = np.zeros(len(db), bool)
    for i in indices[np.argsort(-d[indices], kind="stable")]:
        if not marked[max(0, i - gap + 1):i + gap].any():
            marked[i] = True
    return marked


def measure(y):
    frames = np.lib.stride_tricks.sliding_window_view(y, N)[::HOP]
    values = np.vstack([metrics(frames[i:i + 512]) for i in range(0, len(frames), 512)])
    t = (np.arange(len(values)) * HOP + N / 2) / SR
    return np.column_stack((t, values, bursts(values[:, 0])))


def stats(a):
    peaks = a[a[:, 2] > 0, 2]
    return dict(peaks=int(a[:, 6].sum()),
                median_peak_hz=round(float(np.median(peaks)), 1) if len(peaks) else None,
                periodic_pct=round(100 * float((a[:, 3] > 0).mean()), 2),
                stack_pct=round(100 * float(a[:, 5].mean()), 2))


def windows(a, duration, role):
    # Four-second excerpts chosen for a range of activity patterns, never as syllables.
    if role == "alternate" or duration < 4:
        return
    starts = np.arange(int(duration - 4) + 1)
    counts = np.r_[0, np.cumsum(a[:, 6])]
    scores = counts[np.searchsorted(a[:, 0], starts + 4)] - counts[np.searchsorted(a[:, 0], starts)]
    n = 5 if role == "target" else 2
    chosen = []
    for i in np.argsort(-scores, kind="stable"):
        s = int(starts[i])
        if all(abs(other - s) >= 6 for other in chosen):
            chosen.append(s)
            if len(chosen) == n:
                break
    for s in chosen:
        yield s, s + 4, stats(a[(a[:, 0] >= s) & (a[:, 0] < s + 4)])


def csv_out(path, rows, fields=None):
    with path.open("w", newline="", encoding="utf-8") as fp:
        writer = csv.DictWriter(fp, fieldnames=fields or list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def run(root, out, extra):
    collection = list(catalog(root))
    for rel in extra:
        path = (root / rel).resolve()
        short = path.relative_to(root.resolve())
        if short.parts[0] != "field" or path.suffix.lower() not in {".wav", ".mp3", ".flac", ".m4a", ".ogg"}:
            raise ValueError("Put extra audio in data/references/field/<session>/")
        collection.append(("field_" + hashlib.sha256(short.as_posix().encode()).hexdigest()[:12],
                           root / short, "field"))
    if not collection:
        raise SystemExit("No recordings found under " + str(root))
    (out / "frames").mkdir(exist_ok=True, parents=True)
    inv = root / "source-inventory.json"
    lookup = {item["path"]: item["sha256"] for item in json.loads(inv.read_text(encoding="utf-8-sig"))["files"]} if inv.exists() else {}
    manifest, trials, channels = [], [], []
    if len(set(k for k, _, _ in collection)) != len(collection):
        raise ValueError("Repeated ID or file. Check the input paths.")
    for code, path, role in collection:
        name = path.relative_to(root).as_posix()
        with path.open("rb") as f:
            h = hashlib.sha256()
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        digest = h.hexdigest()
        meta = json.loads(subprocess.check_output([
            "ffprobe", "-v", "error", "-select_streams", "a:0", "-of", "json",
            "-show_entries", "stream=sample_rate,channels,codec_name,bit_rate", str(path)]))["streams"][0]
        # Analyze channels separately. Never infer caller or event counts from stereo.
        best = None
        for channel in range(int(meta["channels"])):
            y = decode(path, channel)
            level = 10 * np.log10(np.mean(y**2, dtype=np.float64) + 1e-12)
            trace = measure(y)
            channels.append(dict(id=code, channel=channel, dbfs=round(float(level), 2),
                                 above_full_scale=int(np.sum(np.abs(y) > 1)), **stats(trace)))
            np.savetxt(out / "frames" / f"{code}_c{channel}.csv.gz", trace,
                       delimiter=",", header=",".join(FIELDS), comments="",
                       fmt=["%.3f", "%.2f", "%.2f", "%.2f", "%.4f", "%d", "%d"])
            if best is None or level > best[0]:
                best = (level, channel, trace, len(y) / SR)
            del y, trace
        _, channel, a, duration = best
        row = dict(id=code, path=name, role=role, seconds=round(duration, 5), sha256=digest,
                   inventory_match=lookup.get(name) == digest if name in lookup else None,
                   codec=meta["codec_name"], rate=int(meta["sample_rate"]), channels=meta["channels"],
                   bitrate=meta.get("bit_rate"), selected_channel=channel, **stats(a))
        manifest.append(row)
        print(code, row["seconds"], stats(a), flush=True)
        segments = list(windows(a, duration, role))
        # Include known excerpts under their parent timeline, without the duplicate cuts.
        if code == "v2_09_mp3":
            for start in (205, 222):
                if start + 4 <= duration and all(abs(start - t[0]) >= 4 for t in segments):
                    segments.append((start, start + 4, stats(a[(a[:, 0] >= start) & (a[:, 0] < start+4)])))
        for i, (s, e, measures) in enumerate(segments):
            trials.append(dict(id=f"{code}_{i}", path=name, start_s=s, end_s=e, role=role,
                               channel=channel, **measures))
        del a, best
    csv_out(out / "inventory.csv", manifest)
    csv_out(out / "channels.csv", channels)
    csv_out(out / "windows.csv", trials, ["id", "path", "start_s", "end_s", "role", "channel",
                                        "peaks", "median_peak_hz", "periodic_pct", "stack_pct"])
    info = dict(python=platform.python_version(), numpy=np.__version__,
                ffmpeg=subprocess.check_output(["ffmpeg", "-version"], text=True).splitlines()[0],
                script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                channel="all independently, louder by RMS for review", sample_rate=SR,
                samples_per_frame=N, hop=HOP, fft=FFT,
                frame_count_units="10 ms hops, overlapping, dependent",
                scope="descriptive only; zeros in period_hz denote no confident estimate")
    (out / "run.json").write_text(json.dumps(info, indent=2), encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extra", action="append", default=[], help="Relative field/session/clip.wav. Repeat to add more.")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    run(args.root, args.out, args.extra)
