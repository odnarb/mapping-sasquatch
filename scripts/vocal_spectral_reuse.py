"""Playback-rate-tolerant screen for short common passages, independent of phase.

After vocal_queue_audit.py, run with OPENBLAS_NUM_THREADS=2 and
python -B scripts/vocal_spectral_reuse.py [--controls] [--alternate].
Keeps the highest spectrotemporal correlation per query and reference,
not an exhaustive list of reused intervals. Repetition of a simple sound
can also score highly. Confirm proposals with independently aligned audio.
"""
import argparse
import hashlib
import json
import time

import numpy as np

from vocal_animal_controls import BASE, catalog
from vocal_phrase import FRAME, IDS, READINGS, mel_filters, BASE as STORY
from vocal_scan import SR, OUT, decode
from vocal_short_replays import HALF, load_audio, material

HOP = SR//200
LENGTH = 2*HALF
FRAMES = 1+(LENGTH-FRAME)//HOP
SPEEDS = (.99, 1., 1.01)
DEST = OUT/"spectral_reuse"
BANDS = mel_filters().reshape(12, 2, -1).sum(axis=1)


def bands(y):
    """5 ms hops. Clip band energies to 45 dB below the frame maximum."""
    if np.ndim(y) != 1 or len(y) < FRAME or not np.isfinite(y).all():
        raise ValueError("Expected finite mono input")
    frames = np.lib.stride_tricks.sliding_window_view(y, FRAME)[::HOP]
    out = []
    for i in range(0, len(frames), 4096):
        power = np.abs(np.fft.rfft(frames[i:i+4096] * np.hanning(FRAME)))**2
        en = power @ BANDS.T
        log = np.log(np.maximum(en, np.maximum(1e-8, en.max(1, keepdims=True)*10**-4.5)))
        out.append(log-log.mean(1, keepdims=True))
    return np.concatenate(out)


def signatures(bank):
    """Remove stationary band bias and normalize the entire time-frequency plane."""
    centered = bank-bank.mean(-2, keepdims=True)
    scale = np.linalg.norm(centered, axis=(-2,-1), keepdims=True)
    return centered/np.maximum(scale, 1e-8)


def warp(y, rate):
    # Smoothed analysis filters reduce the effect of linear interpolation.
    t = np.arange(-HALF, HALF)
    return np.interp(t/rate, t, y)


def compare(queries, matrix, blocked, chunk=1536):
    """Windowed cosine search with a shared bank. Every candidate gets its own norm."""
    q, n, d = queries.shape
    if matrix.shape[1] != d or len(blocked) != q or chunk <= 0 or len(matrix) < n:
        raise ValueError("Incompatible search parameters")
    best = np.full(q, -np.inf)
    index = np.full(q, -1, dtype=int)
    bank = signatures(queries).reshape(q, -1).astype('f')
    starts = np.lib.stride_tricks.sliding_window_view(matrix, n, axis=0).transpose(0, 2, 1)
    for pos in range(0, len(starts), chunk):
        block = signatures(starts[pos:pos+chunk])
        score = bank @ block.reshape(len(block), -1).astype('f').T
        here = .4+(pos+np.arange(len(block)))*HOP/SR
        gaps = np.abs(np.asarray(blocked)[:, None]-here)
        score[gaps < .82] = -np.inf
        bins = np.argmax(score, axis=1)
        current = score[np.arange(q), bins]
        wins = current > best
        best[wins] = current[wins]
        index[wins] = pos+bins[wins]
    return best, index


def build(queries):
    keys = [dict(**k, rate=rate) for k, _, _ in queries for rate in SPEEDS]
    signatures = [bands(warp(x, rate)) for _, x, _ in queries for rate in SPEEDS]
    return keys, np.stack(signatures)


def screen(y, keys, queries, name):
    results = []
    if len(y) < LENGTH:
        return results
    use = [i for i,k in enumerate(keys) if k["check"] in (name, None)]
    exclude = [keys[i]["center"] if keys[i]["source"] == name else np.inf for i in use]
    scores, idx = compare(queries[use], bands(y), exclude)
    for j in range(0, len(scores), len(SPEEDS)):
        winner = j+int(scores[j:j+len(SPEEDS)].argmax())
        if idx[winner] < 0:
            continue
        key = keys[use[winner]]
        center = .4+int(idx[winner])*HOP/SR
        results.append(dict(**key, reference=name, reference_center=round(center, 6),
                            r=round(float(scores[winner]), 7)))
    return results


def recordings(inventory, alt, controls):
    for r in inventory:
        if alt and int(r["channels"]) < 2:
            continue
        ch = int(r["selected_channel"]) ^ int(alt)
        yield r["id"], "field", r["sha256"], load_audio(r, ch)
    if controls:
        for r in catalog(BASE):
            if r["dataset"] != "ESC-50":
                continue
            yield "esc_"+r["source_id"], "animal", r["sha256"], decode(BASE/r["path"], 0)
        for code in READINGS:
            for i in IDS:
                p = STORY/code/f"{i:02d}.mp3"
                yield f"{code}_{i}", "reading", hashlib.sha256(p.read_bytes()).hexdigest(), decode(p, 0)


def run(alternate, controls):
    start = time.monotonic()
    inventory, probes = material()
    keys, bank = build(probes)
    DEST.mkdir(parents=True, exist_ok=True)
    counts = {}
    for name, kind, sha, y in recordings(inventory, alternate, controls):
        rows = screen(y, keys, bank, name)
        key = name+("_alt" if alternate and kind == "field" else "_primary")
        record = dict(name=name, kind=kind, sha256=sha, seconds=len(y)/SR, results=rows)
        (DEST/(key+".json")).write_text(json.dumps(record, indent=2, allow_nan=False)+"\n")
        scores = [k["r"] for k in rows if not k["check"]]
        counts[kind] = max(counts.get(kind, -1), max(scores, default=-1))
        if kind == "field":
            print(name, max(scores, default=None), sum(s >= .60 for s in scores),
                  round(time.monotonic()-start, 2), flush=True)
    print(counts, time.monotonic()-start)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--alternate", action="store_true")
    parser.add_argument("--controls", action="store_true")
    args = parser.parse_args()
    run(args.alternate, args.controls)
