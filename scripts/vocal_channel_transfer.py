"""Estimate out-of-block linear predictability between release channels.

A soundtrack with two channels need not contain two microphones. A successful
filter also cannot distinguish a stable microphone pair from a processed copy.
The result measures redundancy, not speaker or device identity. No waveform
or fitted filter is written. Run after vocal_scan and optionally refined_queue.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np
from vocal_scan import ROOT, OUT, SR, decode

STEP = SR  # one second per fold unit, no sample shared by training and test
FRAME = 1024
BANDS = [(80, 4800), (80, 300), (300, 1200), (1200, 2400), (2400, 4800)]


def blocks(lr, frame=FRAME):
    """Per-second spectral sufficient statistics. Last incomplete second excluded."""
    if lr.ndim != 2 or lr.shape[1] != 2 or not np.isfinite(lr).all():
        raise ValueError("Expected two finite channels")
    total = len(lr) // STEP
    if total < 4 or frame < 32 or frame > STEP or frame % 2:
        raise ValueError("Need >=4 seconds and an even frame")
    wind = np.hanning(frame)
    lr = lr[:total * STEP].reshape(total, STEP, 2)
    powers = []
    for offset in range(0, total, 32):
        cur = lr[offset:offset+32]
        windows = np.lib.stride_tricks.sliding_window_view(cur, frame, axis=1)[:, ::frame//2]
        F = np.fft.rfft(windows * wind, axis=-1)
        ll = (np.abs(F[:, :, 0])**2).sum(axis=1)
        rr = (np.abs(F[:, :, 1])**2).sum(axis=1)
        cross = (F[:, :, 0].conj() * F[:, :, 1]).sum(axis=1)
        powers.append(np.stack([ll, rr, cross], axis=1))
    return np.concatenate(powers)


def masked_average(power, labels):
    """Apply to each 1 s test block a filter fit on its other fold only."""
    if power.shape[0] != len(labels) or set(labels) != {0, 1}:
        raise ValueError("Two populated folds required")
    train = np.stack([power[labels != f].mean(axis=0) for f in (0, 1)])
    return train[np.asarray(labels)]


def evaluate(power, training, band=(80, 4800), ridge=.001, mask=None):
    """Symmetric R^2. Predict zero is the baseline, negative values are allowed."""
    if power.shape != training.shape or ridge <= 0:
        raise ValueError("Need aligned powers and positive ridge")
    freq = np.fft.rfftfreq((power.shape[-1]-1)*2, 1/SR)
    bins = (freq >= band[0]) & (freq < band[1])
    if not bins.any():
        raise ValueError("Empty band")
    if mask is None:
        mask = np.ones(len(power), bool)
    train = training[mask][:, :, bins]
    test = power[mask][:, :, bins]
    summary = {}
    for name, a, b, conj in [("L_to_R", 0, 1, False), ("R_to_L", 1, 0, True)]:
        xx = train[:, a].real
        xy = train[:, 2].conj() if conj else train[:, 2]
        penalty = ridge * xx.mean(axis=1, keepdims=True) + 1e-20
        h = xy / (xx+penalty)
        cross = test[:, 2].conj() if conj else test[:, 2]
        target = test[:, b].real.sum(axis=1)
        valid = target > 1e-8
        if not valid.any():
            summary[name] = None
            continue
        gain = (2*(h.conj()*cross).real - np.abs(h)**2 * test[:, a].real).sum(axis=1)
        summary[name] = dict(energy_gain=float(gain.sum()/target.sum()),
                             median_block=float(np.median(gain[valid]/target[valid])),
                             seconds=int(valid.sum()), positive=int((gain[valid] > 0).sum()))
    return summary


def coherence_stats(lr, centers=(), frame=FRAME):
    power = blocks(lr, frame)
    count = len(power)
    clock = np.arange(count)
    seconds = lr[:STEP*count].reshape(count, STEP, 2)
    # Independent time-domain check on every included sample, zero lag.
    flat = seconds.reshape(-1, 2)
    xy = np.einsum("ij,ik->jk", flat, flat, dtype=np.float64)
    similarity = xy[0, 1]/np.sqrt(max(xy[0, 0]*xy[1, 1], 1e-30))
    level = 10*np.log10((xy[0, 0]+1e-16)/(xy[1, 1]+1e-16))
    side = 10*np.log10(max(1e-16, 1 - 2*xy[0, 1]/max(np.trace(xy), 1e-30)))
    out = dict(full_seconds=count, lag0=float(similarity), left_minus_right_db=float(level),
               difference_over_total_db=float(side), frame=frame)
    selected = np.zeros(count, dtype=bool)
    for c in centers:
        selected |= (clock+1 > c-.4) & (clock < c+.4)
    for name, lab in [("alternating", clock%2), ("halves", (clock >= count//2).astype(int))]:
        tr = masked_average(power, lab)
        out[name] = {f"{lo}-{hi}":evaluate(power, tr, (lo,hi)) for lo,hi in BANDS}
        if selected.any():
            out[name]["queue_intersecting_seconds"] = evaluate(power, tr, mask=selected)
    return out


def run(rows, queue, frame):
    output = {"timing": "1 s nonoverlapping blocks, incomplete tail excluded",
              "ridge": .001, "sample_rate": SR, "files": {}}
    for row in rows:
        if int(row["channels"]) != 2:
            continue
        name = row["id"]
        path = (ROOT / row["path"]).resolve()
        path.relative_to(ROOT.resolve())
        if hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
            raise ValueError("Source does not match inventory")
        lr = np.stack([decode(path, k) for k in range(2)], axis=1)
        centers = queue.get(name, {}).get("strict", {}).get("centers", [])
        summary = coherence_stats(lr, centers, frame)
        summary["source_sha256"] = row["sha256"]
        output["files"][name] = summary
        print(name, "cosine", round(summary["lag0"], 5), "alternating, halves",
              [round(r["energy_gain"], 4) if r else None for key in ("alternating","halves")
               for r in summary[key]["80-4800"].values()], flush=True)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frame", type=int, default=FRAME)
    parser.add_argument("--output", type=Path, default=OUT / "channel_transfer.json")
    args = parser.parse_args()
    src = OUT / "refined_queue.json"
    queue = json.loads(src.read_text())["tracks"] if src.is_file() else {}
    with (OUT / "inventory.csv").open(encoding="utf-8-sig") as fp:
        output = run(list(csv.DictReader(fp)), queue, args.frame)
    if queue:
        output["queue_sha256"] = hashlib.sha256(src.read_bytes()).hexdigest()
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(json.dumps(output, indent=2, allow_nan=False)+"\n", encoding="utf-8")
