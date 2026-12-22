"""Phase sensitivity of global 800 ms DTW searches on the refined strict queue.

Run python -B scripts/vocal_phase_null.py after vocal_refined_queue.py.
Use --synthetic to stress the procedure on independent synthetic spectra.
Both modes require the optional CUDA backend. No listener files are read.

All query events and bands share a temporal phase rotation at each frequency.
Anchors stay fixed. The second variant holds each track's empirical trajectory
fixed while rotating its deviations. This preserves aggregate energy but can
change individual RMS. Neither is a calibrated test for natural recordings.
The FFT treats boundaries as periodic and selection can align central peaks.
Unpacked and alternate-channel results are paired sensitivities only.
"""
import argparse
import hashlib
import json

import numpy as np

from vocal_cuda_dtw import distances
from vocal_field_order import A, B, locations
from vocal_order_bias import SCENARIOS, spectra
from vocal_phrase import WIDTH, distances as reference
from vocal_refined_queue import DEST as INDEX
from vocal_reuse_index import DEST as PARENT, disjoint
from vocal_scan import OUT
from vocal_short_replays import load_audio, read_csv

DEST = OUT/"phase_null.json"
SYNTHETIC = OUT/"phase_bias.json"
SEED = 90147131
DRAWS = 1999
METHODS = ("phase", "template")
METRICS = ("best", "median_nearest")
TRIALS = 40
SHAPE = (16, 36)
RHO = .9


def normalize(x):
    """Equalize residual spectral RMS over time and bands for each window."""
    rms = np.sqrt((x*x).mean((1, 2), keepdims=True))
    if not np.isfinite(rms).all() or np.any(rms < 1e-12):
        raise ValueError("Residual has zero or invalid RMS")
    return x/rms


def factors(seed, draws=DRAWS):
    """Identity first. Unit-modulus factors, real-valued DC and Nyquist."""
    rng = np.random.default_rng(seed)
    z = np.ones((draws+1, WIDTH//2+1), dtype=np.complex128)
    z[1:, 1:-1] = np.exp(2j*np.pi*rng.random((draws, WIDTH//2-1)))
    z[1:, -1] = rng.choice((-1., 1.), size=draws)
    return z


def template(x, groups):
    """Per-track mean trajectory across queries. No label from the anchors."""
    groups = np.asarray(groups)
    if groups.shape != (len(x),):
        raise ValueError("One group per query required")
    y = np.empty_like(x)
    for k in np.unique(groups):
        where = groups == k
        y[where] = x[where].mean(0)
    return y


def rotate(x, z, fixed):
    """[rotation, query, time, band]. Phase operates on the time axis only."""
    coeff = np.fft.rfft(x-fixed, axis=1)
    return fixed + np.fft.irfft(coeff[None]*z[:, None, :, None], n=WIDTH, axis=2)


def summarize(s):
    """Include ties against the actual order. Quantiles omit original."""
    low, median, high = np.quantile(s[1:], [.05, .5, .95])
    return dict(actual=float(s[0]), rank=int((s <= s[0]+1e-10).sum()),
                draws_as_good=int((s[1:] <= s[0]+1e-10).sum()),
                low=float(low), median=float(median), high=float(high),
                relative_gain=1-float(s[0])/max(1e-15, float(median)))


def block_size(q):
    # Bound each batch to ~32 MiB of input doubles, apart from FFT temporaries.
    return max(1, (32*1024**2)//q.nbytes)


def rotations(q, z, fixed):
    block = block_size(q)
    for i in range(0, len(z), block):
        yield rotate(q, z[i:i+block], fixed)


def costs(x, a):
    n, nq, width, bands = x.shape
    return distances(x.reshape(-1, width, bands), a).reshape(n, nq, len(a))


def statistics(d):
    nearest = d.min(axis=1)
    return np.stack([nearest.min(1), np.median(nearest, axis=1)])


def search(batches, a, check=None):
    """Rerun best-anywhere and median anchor's nearest query under every draw."""
    stats = []
    rms_range = [np.inf, -np.inf]
    for i, x in enumerate(batches):
        rms = np.sqrt((x*x).mean((2, 3)))
        rms_range = [min(rms_range[0], float(rms.min())), max(rms_range[1], float(rms.max()))]
        d = costs(x, a)
        if i == 0 and check is not None:
            np.testing.assert_allclose(d[0], check, atol=1e-10, rtol=0)
        stats.append(statistics(d))
    values = np.concatenate(stats, axis=1)
    result = {name: summarize(s) for name, s in zip(METRICS, values)}
    return dict(**result, rms_range=rms_range)


def score(q, a, z, fixed, check=None):
    return search(rotations(q, z, fixed), a, check)


def check_packing(tracks):
    """Repack from centers to ensure dropped windows cannot affect selection."""
    for track in tracks.values():
        strict = track["strict"]
        rows = [dict(start_s=t-.4, end_s=t+.4, center_s=t) for t in strict["centers"]]
        if disjoint(rows) != strict["packed"]:
            raise ValueError("Stale packed centers")


def source():
    data = INDEX.read_bytes()
    index = json.loads(data)
    if index["parent_sha256"] != hashlib.sha256(PARENT.read_bytes()).hexdigest():
        raise ValueError("Refined queue has stale parent")
    check_packing(index["tracks"])
    return index, hashlib.sha256(data).hexdigest()


def channels(index):
    fields = [t for t in index["tracks"] if t.startswith("field_")]
    if len(fields) != 1:
        raise ValueError("Expected one non-album field track")
    inventory = {r["id"]: r for r in read_csv(OUT/"inventory.csv")}
    for alt in (False, True):
        audio = {}
        for name in [A, B]+fields:
            r = inventory[name]
            if r["sha256"] != index["hashes"][name]:
                raise ValueError("Stale exclusion list")
            channel = int(r["selected_channel"]) ^ int(alt and int(r["channels"]) == 2)
            audio[name] = load_audio(r, channel)
        yield alt, audio, fields


def run():
    index, digest = source()
    tracks = index["tracks"]
    z = factors(SEED)
    rows = []
    for alt, audio, fields in channels(index):
        plans = [("within", [A], [B]), ("across", [A, B], fields)]
        for packed in (True, False):
            for comparison, qnames, anames in plans:
                labels, x = locations(audio, tracks, qnames, "strict", packed)
                _, y = locations(audio, tracks, anames, "strict", packed)
                q, a = normalize(x["residual"]), normalize(y["residual"])
                groups = [name for name, _ in labels]
                cpu = reference(q, a)
                pair = [int(v) for v in np.unravel_index(cpu.argmin(), cpu.shape)]
                row = dict(comparison=comparison, alternate=alt, packed=packed,
                           queries=len(q), anchors=len(a), best_indices=pair, methods={})
                for method, fixed in zip(METHODS, (0., template(q, groups))):
                    res = score(q, a, z, fixed, check=cpu)
                    row["methods"][method] = res
                    print(comparison, alt, packed, len(q), len(a), method,
                          [res[m]["rank"] for m in METRICS], flush=True)
                rows.append(row)
    obj = dict(index_sha256=digest, seed=SEED, draws=DRAWS,
               interpretation="Descriptive ranks including actual. No calibrated p-values.",
               mask="strict", features="unit-rms residual", results=rows)
    DEST.write_text(json.dumps(obj, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    return obj


def top_counts(records, methods=METHODS):
    ranks = np.asarray(records)
    if (not 1 <= len(records) <= TRIALS or ranks.dtype.kind not in "iu" or
            ranks.shape != (len(records), len(SCENARIOS), len(methods), len(METRICS)) or
            ranks.min() < 1 or ranks.max() > DRAWS+1):
        raise ValueError("Invalid phase rank table")
    return (ranks <= (DRAWS+1)//20).sum(0).tolist()


def stress(path, methods, seeds, evaluator):
    """Checkpoint paired AR trials with identical inputs across controls."""
    nq, na = SHAPE
    records = []
    design = dict(version=1, **seeds, shape=list(SHAPE), draws=DRAWS, scenarios=list(SCENARIOS),
                  trials=TRIALS, rho=RHO, methods=list(methods), metrics=list(METRICS),
                  axes=["trial", "scenario", "method", "metric"])
    if path.exists():
        old = json.loads(path.read_text())
        records = old["ranks"]
        if old["design"] != design or old["top100"] != top_counts(records, methods):
            raise ValueError("Different design or corrupt previous stress check")
    for i in range(len(records), TRIALS):
        rng = np.random.default_rng([SEED, 1, i])
        noise = rng.standard_normal((nq+na, WIDTH, 24))
        trial = []
        for scenario in SCENARIOS:
            x = spectra(noise, RHO, scenario)
            x = normalize(x-x.mean(1, keepdims=True))
            s = evaluator(x[:nq], x[nq:], i)
            trial.append([[s[k][m]["rank"] for m in METRICS] for k in methods])
        records.append(trial)
        counts = top_counts(records, methods)
        obj = dict(design=design, ranks=records, top100=counts)
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(obj, allow_nan=False)+"\n", encoding="utf-8")
        temp.replace(path)
        print(i+1, counts, flush=True)


def synthetic():
    """Paired stress check at packed within shape. Independent AR innovations."""
    def evaluate(q, a, i):
        z = factors([SEED, 2, i])
        return dict(phase=score(q, a, z, 0.), template=score(q, a, z, q.mean(0, keepdims=True)))

    stress(SYNTHETIC, METHODS, dict(seed=SEED), evaluate)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--synthetic", action="store_true", help="Run paired AR controls only")
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True, parents=True)
    if args.synthetic:
        synthetic()
    else:
        run()
