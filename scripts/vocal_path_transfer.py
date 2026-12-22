"""Trace exact DTW evidence and stress-test frequency-range transfer.

Run python -B scripts/vocal_path_transfer.py. Use --controls for the paired
real recordings in vocal_orientation_controls.py, with sources and licenses
as in vocal_phrase_transfer.py and vocal_digit_pairs.py. No listener files.

Each range is independently preprocessed. The other range fixes pair selection
and the entire alignment path before scoring. At test time each competing pair
is evaluated on its own training-only path. No range is an independent sample:
broadband events, harmonics, temporal envelopes and speakers span frequencies.
The full-band path attribution follows an earlier exploratory winner.
"""
import argparse
import json

import numpy as np

import vocal_phase_null as phase
from vocal_field_order import features
from vocal_phrase import WIDTH, FRAME, BAND, mel_filters
from vocal_scan import SR, OUT, decode

DEST = OUT/"path_transfer.json"
CONTROLS = OUT/"path_transfer_controls.json"
HALF = WIDTH*FRAME//2
RANGES = {"low": slice(0, 10), "guard": slice(10, 14), "high": slice(14, 24)}
TOL = 1e-9


def local(q, a):
    """[pair, query frame, anchor frame] distances, query-major order."""
    d = ((q**2).sum(-1)[:, None, :, None] + (a**2).sum(-1)[None, :, None, :]
         - 2*q[:, None]@a.transpose(0, 2, 1)[None])
    return np.maximum(d, 0.).reshape(-1, WIDTH, WIDTH)


def align(q, a):
    """Backtrack optimal paths. Ties prefer diagonal, vertical, horizontal."""
    d = local(q, a)
    n = len(d)
    prior = np.full((WIDTH+1, WIDTH+1, n), np.inf)
    prior[0, 0] = 0
    pred = np.zeros((WIDTH, WIDTH, n), dtype=np.uint8)
    for i in range(WIDTH):
        for j in range(max(0, i-BAND), min(WIDTH, i+BAND+1)):
            c = d[:, i, j]
            options = np.stack([prior[i, j]+c, prior[i, j+1], prior[i+1, j]])
            pred[i, j] = options.argmin(0)
            prior[i+1, j+1] = c+options.min(0)
    indices = np.arange(n)
    i, j = [np.full(n, WIDTH-1) for _ in range(2)]
    rows, cols, weight = [np.zeros((n, 2*WIDTH-1), dtype=np.int32) for _ in range(3)]
    for k in range(2*WIDTH-1):
        live = i >= 0
        if not live.any():
            break
        op = pred[i[live], j[live], indices[live]]
        rows[live, k], cols[live, k] = i[live], j[live]
        weight[live, k] = 1+(op == 0).astype(int)
        i[live] -= (op != 2)
        j[live] -= (op != 1)
    if np.any(i != -1) or np.any(j != -1) or np.any(weight.sum(1) != 2*WIDTH):
        raise ArithmeticError("Invalid alignment path")
    paths = rows, cols, weight
    result = prior[-1, -1]/(2*WIDTH)
    np.testing.assert_allclose(evaluate(d, paths), result, rtol=0, atol=TOL)
    np.testing.assert_allclose(result, phase.reference(q, a).ravel(), rtol=0, atol=TOL)
    return result, paths


def evaluate(costs, paths):
    i, j, w = paths
    return (costs[np.arange(len(w))[:, None], i, j]*w).sum(1)/(2*WIDTH)


def project_out_slope(z):
    u = np.linspace(-1., 1., z.shape[-1])
    u /= np.sqrt(np.mean(u**2))
    return z-(z*u).mean(2, keepdims=True)*u


def bands(power, key, detrend):
    """Independent flooring, offsets and scaling within one frequency range."""
    if key not in ("low", "high"):
        raise ValueError("Guard bands may not enter either representation")
    x = power[:, :, RANGES[key]]
    floor = np.maximum(1e-20, x.max((1, 2), keepdims=True)*1e-6)
    z = np.log(np.maximum(x, floor))
    z -= z.mean(2, keepdims=True)
    z -= z.mean(1, keepdims=True)
    if detrend:
        z = project_out_slope(z)
    return phase.normalize(z)


def inputs(waves):
    frames = np.asarray(waves, float).reshape(len(waves), WIDTH, FRAME)
    power = abs(np.fft.rfft(frames*np.hanning(FRAME)))**2
    x = features(np.asarray(waves))
    return power@mel_filters().T, phase.normalize(x["energy"]), phase.normalize(x["residual"])


def attribution(q, a, row, paths):
    """Additive local costs using the training metric's actual path weights."""
    i, j, w = (x[row] for x in paths)
    active = w > 0
    i, j, w = i[active], j[active], w[active]/(2*WIDTH)
    qi, aj = divmod(row, len(a))
    z = q[qi, i]-a[aj, j]
    cost = w[:, None]*z**2
    qcenter, acenter = [(v >= 16) & (v < 24) for v in (i, j)]
    masks = {"both": qcenter & acenter, "query_only": qcenter & ~acenter,
             "anchor_only": ~qcenter & acenter, "neither": ~qcenter & ~acenter}
    slope = z-project_out_slope(z[:, None])[:, 0]
    return dict(query=qi, anchor=aj, total=float(cost.sum()),
                by_band={k: float(cost[:, sl].sum()) for k, sl in RANGES.items()},
                slope_component=float((w[:, None]*slope**2).sum()),
                centers={k: dict(cost=float(cost[m].sum()), weight=float(w[m].sum()))
                         for k, m in masks.items()},
                mean_abs_lag_ms=float(20*np.sum(w*abs(i-j))), max_abs_lag_ms=int(20*max(abs(i-j))),
                diagonal_weight=float(w[w == 2/(2*WIDTH)].sum()),
                path=[[int(r), int(c), int(round(v*2*WIDTH))] for r, c, v in zip(i[::-1], j[::-1], w[::-1])])


def trace(q, a):
    f, paths = align(q, a)
    r, reverse = align(q, a[:, ::-1])
    best, second = (int(v) for v in np.argsort(f, kind="stable")[:2])
    return dict(winner=attribution(q, a, best, paths), runner_up=attribution(q, a, second, paths),
                reverse_same_pair=attribution(q, a[:, ::-1], best, reverse),
                reverse_winner=attribution(q, a[:, ::-1], int(r.argmin()), reverse))


def locked(q, a, paths, reverse, winner):
    d = local(q, a)
    f = evaluate(d, paths)
    r = evaluate(local(q, a[:, ::-1]), reverse)
    straight = np.diagonal(d, axis1=1, axis2=2).mean(1)
    return dict(rank=int((f <= f[winner]+TOL).sum()), original=float(f[winner]),
                reversed=float(r[winner]), straight=float(straight[winner]),
                reversal_gain=float(r[winner]-f[winner]), warp_gain=float(straight[winner]-f[winner]))


def compare(qwaves, awaves, full=False):
    qpow, qe, q = inputs(qwaves)
    apow, ae, a = inputs(awaves)
    checks = []
    for detrend in (False, True):
        for train, test in (("low", "high"), ("high", "low")):
            u, v = bands(qpow, train, detrend), bands(apow, train, detrend)
            f, paths = align(u, v)
            _, reverse = align(u, v[:, ::-1])
            winner = int(f.argmin())
            qi, aj = divmod(winner, len(a))
            query, anchor = bands(qpow, test, detrend), bands(apow, test, detrend)
            held = locked(query, anchor, paths, reverse, winner)
            energy = locked(qe, ae, paths, reverse, winner)
            checks.append(dict(train=train, test=test, detrend=detrend, query=qi, anchor=aj,
                               train_best=float(f[winner]), held=held, energy=energy))
    obj = dict(queries=len(q), anchors=len(a), checks=checks)
    if full:
        obj["trace"] = trace(q, a)
    return obj


def field():
    index, digest = phase.source()
    rows = []
    for alt, audio, fields in phase.channels(index):
        def waves(names):
            clips = []
            for name in names:
                for t in index["tracks"][name]["strict"]["packed"]:
                    k = round(t*SR)
                    clips.append(audio[name][k-HALF:k+HALF])
            return np.stack(clips)
        row = compare(waves([phase.A, phase.B]), waves(fields), full=True)
        rows.append(dict(alternate=alt, **row))
    obj = dict(index_sha256=digest, ranks="All candidates, each locked to training-only warp",
               reverse_indices="Anchor frame positions in reversed order for the two reverse paths.",
               results=rows)
    DEST.write_text(json.dumps(obj, allow_nan=False, indent=2)+"\n", encoding="utf-8")


def controls():
    import vocal_digit_pairs as digits
    import vocal_phrase_transfer as source
    from vocal_orientation_controls import peak_window

    gallery, opening, absent = [], [], []
    for row, path in source.reader_files():
        role = row["cohort"]
        pool = {"anchor": gallery, "opening": opening, "printed_absence": absent}.get(role)
        if pool is not None:
            x = source.extent(decode(path), True)[0]
            pool.append(x[:2*HALF])
    animals = {}
    for row, path in source.animal_files():
        if row["source"] not in animals:
            animals[row["source"]] = peak_window(decode(path))
    report = dict(opening=compare(gallery, opening), animals=compare(gallery, list(animals.values())),
                  absent=[compare(gallery, g) for g in np.split(np.stack(absent), 6)])
    samples, fingerprint = digits.load_samples(digits.SOURCE)
    tokens = {k: digits.token(v, "fixed") for k, v in samples.items()}

    def pairs(idx, speaker, order):
        return np.stack([np.concatenate([tokens[idx, speaker, j+i] for i in order])
                         for j in range(0, 10, 2)])

    q = [pairs(9, s, (0, 1)) for s in digits.SPEAKERS]
    for key, order in (("same", (0, 1)), ("swapped", (1, 0))):
        a = [pairs(0, s, order) for s in digits.SPEAKERS]
        report[key] = dict(pooled=compare(np.vstack(q), np.vstack(a)),
                           within=[compare(x, y) for x, y in zip(q, a)])
    report["digit_fingerprint"] = fingerprint
    CONTROLS.write_text(json.dumps(report, allow_nan=False, indent=2)+"\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--controls", action="store_true", help="Run the recorded panels only")
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True, parents=True)
    if args.controls:
        controls()
    else:
        field()
