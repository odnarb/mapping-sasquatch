"""Independent native stereo check of constant-delay short replay proposals.

Run python -B scripts/vocal_native_check.py --all-pairs after both channel
passes of vocal_short_replays.py. With no arguments check V2 T9 vs T3.
Uses the proposed file pair, probe time and nearest whole second of lag.
No resampling, speed adjustment or use of fitted subsample timing. Only
tests identical-rate 44.1 kHz stereo. Writes private diagnostics, no audio.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import subprocess

import numpy as np

SR = 44100
STEP = SR//10
HALF = 4*STEP
SEARCH = SR//2
ROOT = Path("data/references")
OUT = Path("data/analysis/vocal")


def native(row):
    path = (ROOT/row["path"]).resolve()
    path.relative_to(ROOT.resolve())
    if hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
        raise ValueError("Source differs from inventory")
    info = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-of", "json", "-select_streams", "a:0",
        "-show_entries", "stream=sample_rate,channels", str(path)]))["streams"][0]
    if int(info["sample_rate"]) != SR or info["channels"] != 2:
        raise ValueError("Need original 44100 Hz stereo")
    buf = subprocess.check_output([
        "ffmpeg", "-v", "error", "-nostdin", "-xerror", "-i", str(path),
        "-map", "0:a:0", "-f", "f32le", "pipe:1"])
    samples = np.frombuffer(buf, dtype="<f4").reshape(-1, 2)
    if not np.isfinite(samples).all():
        raise ValueError("Nonfinite waveform")
    return samples


def peak(x, y):
    """Native-rate normalized cross-correlation. A negative copy is possible."""
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    n = len(x)
    if not 2 <= n <= len(y):
        raise ValueError("Need a search interval at least as long as the template")
    x = x - x.mean()
    length = 1 << (len(y)+n-2).bit_length()
    spectrum = np.fft.rfft(y, length)*np.fft.rfft(x, length).conj()
    dot = np.fft.irfft(spectrum, length)[:len(y)-n+1]
    c = np.r_[0., y.cumsum()]
    q = np.r_[0., (y*y).cumsum()]
    ss = q[n:]-q[:-n] - (c[n:]-c[:-n])**2/n
    energy = x @ x
    valid = ss > n*1e-9
    if not valid.any() or energy <= n*1e-9:
        return None
    score = np.zeros_like(ss)
    score[valid] = abs(dot[valid])/np.sqrt(energy*ss[valid])
    return int(score.argmax())


def stereo(a, b):
    """Final scores from centered PCM, per channel. Silence returns zero."""
    x = a.astype(float) - a.mean(axis=-2, keepdims=True, dtype=float)
    y = b.astype(float) - b.mean(axis=-2, keepdims=True, dtype=float)
    aa, bb = (x*x).sum(axis=-2), (y*y).sum(axis=-2)
    r = (x*y).sum(axis=-2)/np.sqrt(np.maximum(aa*bb, 1e-30))
    return np.where(np.minimum(aa, bb) > 1e-9*a.shape[-2], r, 0.)


def verify(a, b, center, lag_seconds, duration_ms=800):
    """Whole-window checks fit only the central 200 ms. Short ones fit all."""
    if duration_ms not in (200, 400, 800):
        raise ValueError("Unsupported probe duration")
    half = duration_ms*SR//2000
    fit = STEP if duration_ms == 800 else half
    p = round(SR*center)
    guess = round(lag_seconds)*SR
    left = p+guess-fit-SEARCH
    right = p+guess+fit+SEARCH
    result = dict(center_s=center, coarse_lag_s=round(lag_seconds), accepted=False,
                  duration_ms=duration_ms)
    if p-half < 0 or p+half > len(a) or left < 0 or right > len(b):
        return dict(result, reason="incomplete search")
    x = a[p-fit:p+fit]
    y = b[left:right]
    indices = [peak(x[:, c], y[:, c]) for c in range(2)]
    if None in indices:
        return dict(result, reason="quiet fit")
    lags = [guess+i-SEARCH for i in indices]
    result["sample_lags"] = lags
    if lags[0] != lags[1]:
        return dict(result, reason="channel delay disagreement")
    q = p+lags[0]
    if q-half < 0 or q+half > len(b):
        return dict(result, reason="incomplete verification context")
    x = a[p-half:p+half]
    y = b[q-half:q+half]
    raw = stereo(x, y)
    sign = 1 if raw[0] >= 0 else -1
    diff = stereo(np.diff(x, axis=0), np.diff(y, axis=0))
    if duration_ms == 800:
        before = stereo(x[:3*STEP], y[:3*STEP])
        after = stereo(x[-3*STEP:], y[-3*STEP:])
        accepted = (min(sign*raw) >= .75 and min(sign*diff) >= .50 and
                    min(sign*before) >= .45 and min(sign*after) >= .45)
    else:
        halves_x, halves_y = x.reshape(2, half, 2), y.reshape(2, half, 2)
        raw_halves = stereo(halves_x, halves_y)
        diff_halves = stereo(np.diff(halves_x, axis=1), np.diff(halves_y, axis=1))
        before, after = raw_halves
        accepted = (min(sign*raw) >= .90 and min(sign*diff) >= .80 and
                    np.min(sign*raw_halves) >= .70 and np.min(sign*diff_halves) >= .55)
        result["diff_halves"] = diff_halves.tolist()

    def control(delta_a, delta_b):
        i, j = p+delta_a, q+delta_b
        if min(i, j) < half or i+half > len(a) or j+half > len(b):
            return None
        return stereo(a[i-half:i+half], b[j-half:j+half]).tolist()

    result.update(accepted=bool(accepted), polarity=sign, raw=raw.tolist(),
                  diff=diff.tolist(), before=before.tolist(), after=after.tolist(),
                  reference_shift=[control(0, dt) for dt in (-SR, SR)],
                  aligned_neighbors=[control(dt, dt) for dt in (-SR, SR)])
    return result


def scan(a, b, lag, sign):
    """Scan the whole shared clock, joining only adjacent strong 100 ms bins."""
    first = max(0, (-lag+STEP-1)//STEP)
    last = min(len(a), len(b)-lag)//STEP
    good = []
    for i in range(first, last, 50):
        j = min(last, i+50)
        x = a[i*STEP:j*STEP].reshape(-1, STEP, 2)
        y = b[i*STEP+lag:j*STEP+lag].reshape(-1, STEP, 2)
        raw = sign*stereo(x, y)
        diff = sign*stereo(np.diff(x, axis=1), np.diff(y, axis=1))
        valid = ((raw >= .80) & (diff >= .60)).all(axis=1)
        good.extend((i+np.flatnonzero(valid)).tolist())
    groups = []
    for i in good:
        if groups and groups[-1][1] == i:
            groups[-1][1] += 1
        else:
            groups.append([i, i+1])
    return [dict(query_start_s=i/10, query_end_s=j/10,
                 reference_start_sample=i*STEP+lag, reference_end_sample=j*STEP+lag)
            for i, j in groups]


def groups(folder, query=None, reference=None):
    """Union proposals from the two search passes by whole-second seed."""
    result = {}
    for path in sorted(folder.glob("*.json")):
        if not path.stem.endswith(("_primary", "_alt")):
            continue
        data = json.loads(path.read_text(encoding="utf8"))
        for row in data["proposals"]:
            a, b = row["source"], row["reference"]
            if row["check"] or a == b or query and a != query or reference and b != reference:
                continue
            if data["reference"] != b:
                raise ValueError("Unexpected reference ID")
            seeds = result.setdefault((a, b), {})
            key = row["center"], round(row["reference_center"]-row["center"])
            channels = seeds.setdefault(key, [])
            if row["verified"] and row["channel"] not in channels:
                channels.append(row["channel"])
    return {pair: seeds for pair, seeds in result.items() if any(seeds.values())}


def run(query, reference, seeds):
    for key in (query, reference):
        if not re.fullmatch("[a-zA-Z0-9_]+", key):
            raise ValueError("Unexpected track ID")
    if query == reference:
        raise ValueError("Need two distinct tracks")
    with (OUT/"inventory.csv").open(encoding="utf-8-sig") as f:
        inventory = {r["id"]: r for r in csv.DictReader(f)}
    x, y = [native(inventory[k]) for k in (query, reference)]
    probes, shorter = [], []
    for (t, lag), channels in sorted(seeds.items()):
        if channels:
            probes.append(dict(verify(x, y, t, lag), verified_channels=channels))
        for duration in (200, 400):
            result = verify(x, y, t, lag, duration)
            if result["accepted"]:
                shorter.append(result)

    def offsets(accepted):
        return {(r["sample_lags"][0], r["polarity"]) for r in accepted if r["accepted"]}

    def spans(delays):
        return [dict(lag_samples=lag, polarity=sign, intervals=scan(x, y, lag, sign))
                for lag, sign in sorted(delays)]

    full = offsets(probes)
    report = dict(query=query, reference=reference, sr=SR, probes=probes, offsets=spans(full),
                  partial_tests_per_duration=len(seeds), partial_probes=shorter,
                  partial_offsets=spans(offsets(shorter)-full),
                  detected=sum(r["accepted"] for r in probes),
                  source_hashes={k: inventory[k]["sha256"] for k in (query, reference)},
                  limits="Selected probes. Channel agreement is not replication. "
                         "Shorter matches use in-sample fitting, and are exploratory. "
                         "Grid support does not establish edit boundaries, direction or cause.")
    destination = OUT/"native_check"/f"{query}__{reference}.json"
    destination.parent.mkdir(exist_ok=True, parents=True)
    destination.write_text(json.dumps(report, allow_nan=False, indent=2)+"\n", encoding="utf8")
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--query", default="v2_09_mp3")
    p.add_argument("--reference", default="v2_03_mp3")
    p.add_argument("--all-pairs", action="store_true")
    args = p.parse_args()
    filters = (None, None) if args.all_pairs else (args.query, args.reference)
    pairs = groups(OUT/"short_replays", *filters)
    if not pairs:
        p.error("No eligible proposal pairs")
    for pair, seeds in sorted(pairs.items()):
        result = run(*pair, seeds)
        print(pair, "Accepted", result["detected"], "of", len(result["probes"]), "at",
              len(result["offsets"]), "distinct delays, plus",
              len(result["partial_offsets"]), "short-only delays", flush=True)
