"""Characterize the support for local stationary-delay alarms.

Run python -B scripts/vocal_lag_support.py --local after vocal_echo_transfer
and vocal_reuse_index. This is an exploratory follow-up to selected peaks.
A repeated pulse can give a broad stationary peak without any reflection.
Offsets overlap, and channels of a mastered recording are not replicates.
Local source audio and temporary speech perturbations are never saved.
"""
import argparse
from collections import defaultdict
import json
import os
from pathlib import Path
import time

if __name__ == "__main__":
    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[name] = "1"

import numpy as np

import vocal_echo_transfer as vt
import vocal_reuse_index as ri

va, dp = vt.va, vt.dp
N, SR = va.N, va.SR
TOL = round(.001*SR)
BANDS = (125, 500, 1200, 2500, 4500, 7400)
FREQ = np.fft.rfftfreq(va.FFT, 1/SR)
PARTS = np.array([(FREQ >= a) & (FREQ < b) for a, b in zip(BANDS, BANDS[1:])])
CUT = vt.RULE["threshold"]
VARIANTS = ("base", "fixed", "native", "strict", "sensitivity")


def masks(key, sha, index, start):
    """Apply each supplemental layer to the *whole* eligible window."""
    if sha != index["hashes"][key]:
        raise ValueError("Stale supplemental masks")
    layers = index["tracks"][key]["spans"]
    keep = {}
    for name, count in zip(VARIANTS, (0, 1, 3, 4, 5)):
        spans = [s for tag in ri.LAYERS[:count] for s in layers[tag]]
        keep[name] = not ri.intersects(start/SR, (start+N)/SR, spans, .05 if count == 5 else 0.)
    return keep


def peak(y):
    lag, value = va.lags(y)[vt.RULE["index"]]
    return dict(lag=lag, score=value, alarm=abs(value) >= CUT)


def matches(a, b):
    return abs(a["lag"]-b["lag"]) <= TOL and a["score"]*b["score"] > 0.


def support(y, chosen):
    """Test spectral breadth, harmonically related lags and time concentration.

    Each band's strongest peak competes against every other eligible delay in
    that band. The time concentration is the largest absolute 64 ms dot product
    divided by the sum of all blockwise absolute dot products at the chosen lag.
    These features are descriptive, not a combined binary classifier.
    """
    lag = chosen["lag"]
    z = y-y.mean()
    mag = abs(np.fft.rfft(z, va.FFT))**.70
    curves = np.fft.irfft(np.vstack((mag, PARTS*mag)), va.FFT)
    curves /= np.maximum(curves[:, :1], 1.e-30)
    bands = []
    for row in curves[1:]:
        k = int(abs(row[va.FIRST:va.LAST+1]).argmax())+va.FIRST
        best = dict(lag=k, score=float(row[k]))
        bands.append(dict(**best, agrees=matches(chosen, best), at_lag=float(row[lag])))
    related = []
    for ratio in (.25, 1/3, .5, 2, 3, 4):
        point = round(ratio*lag)
        if point < va.FIRST or point > va.LAST:
            continue
        left, right = max(va.FIRST, point-TOL), min(va.LAST, point+TOL)
        k = int(abs(curves[0, left:right+1]).argmax())+left
        s = float(curves[0, k])
        related.append(dict(ratio=ratio, lag=k, score=s, alarm=abs(s) >= CUT))

    block = 1024
    start = np.arange(0, len(z)-lag, block)
    product = np.add.reduceat(z[:-lag]*z[lag:], start)
    absolute = abs(product)
    strongest = int(np.argmax(absolute))
    fraction = float(absolute[strongest]/max(absolute.sum(), 1.e-30))
    return dict(bands=bands, agreeing_bands=sum(b["agrees"] for b in bands),
                related=related, other_lags=sum(b["alarm"] for b in related),
                concentration=fraction, strongest_block_s=float(start[strongest]/SR))


def offsets(y, start, chosen):
    """Quarter-window shifts. Keep only windows fully inside this file."""
    records = []
    for k in (-2, -1, 0, 1, 2):
        i = start+k*N//4
        if i < 0 or i+N > len(y):
            continue
        z = y[i:i+N]
        if z.std() < 10**(vt.FLOOR_DB/20):
            continue
        p = peak(z)
        records.append(dict(start_s=i/SR, agrees=p["alarm"] and matches(chosen, p), **p))
    return records


def inspect(y, start, chosen, other=None):
    result = support(y[start:start+N], chosen)
    result["offsets"] = offsets(y, start, chosen)
    if other is not None:
        a, b = y[start:start+N], other[start:start+N]
        result["other_offsets"] = offsets(other, start, chosen)
        if b.std() > 0:
            result["channel_r"] = float(np.corrcoef(a, b)[0, 1])
    return result


def collect(records):
    """Condition on original lag alarms. Repeated observations are dependent."""
    if not records:
        return dict(n=0)
    bands = [r["agreeing_bands"] for r in records]
    return dict(n=len(records), band_counts=np.bincount(bands, minlength=len(BANDS)).tolist(),
                related=sum(r["other_lags"] > 0 for r in records),
                median_concentration=float(np.median([r["concentration"] for r in records])),
                matching_offsets=sum(o["agrees"] for r in records for o in r["offsets"]),
                available_offsets=sum(len(r["offsets"]) for r in records))


def repeated_pulses(count=64):
    """No echoes. Generate periodic pulse trains with or without timing jitter."""
    groups = defaultdict(list)
    for seed in range(7200, 7200+count):
        rng = np.random.default_rng(seed)
        gap = int(rng.integers(round(.090*SR), round(.385*SR)))
        n = round(.065*SR)
        pulse = rng.normal(size=n)*np.hanning(n)
        base = rng.normal(size=N)*.025
        for name, jitter in (("exact", 0), ("jitter", round(.003*SR))):
            signal = base.copy()
            for i in range(120, N-n-jitter, gap):
                j = i+int(rng.integers(-jitter, jitter+1))
                signal[j:j+n] += pulse*rng.uniform(.8, 1.2)
            chosen = peak(signal)
            if chosen["alarm"]:
                groups[name].append(inspect(signal, 0, chosen))
    return {name: dict(seeds=count, **collect(groups[name])) for name in ("exact", "jitter")}


def run():
    begin = time.perf_counter()
    source = va.DEST/"transfer.json"
    index_file = dp.OUT/"reuse_index.json"
    prior = json.loads(source.read_text(encoding="utf8"))
    reuse = json.loads(index_file.read_text(encoding="utf8"))
    if prior["rule"] != vt.RULE or prior["sr"] != SR or prior["window"] != N:
        raise ValueError("Incompatible prior search")
    inventory = {x["id"]: x for x in dp.rows(dp.OUT/"inventory.csv")}
    summaries = defaultdict(list)
    counts, alarms, visited = {}, [], set()
    for key, group, detail, raw, meta, spans in vt.sources():
        clip = prior["clips"][key]
        if key in visited or meta != clip["provenance"]:
            raise ValueError("Changed or duplicate source")
        visited.add(key)
        y = raw.astype(float)
        other = None
        if key in inventory and int(inventory[key]["channels"]) == 2:
            other = dp.decode(dp.ROOT/inventory[key]["path"], 1-meta["channel"]).astype(float)
        blocks = {int(i): r["original"] for i, r in clip["blocks"].items()}
        available = {s for s, _, reason in vt.windows(y, spans) if not reason}
        if available != set(blocks):
            raise ValueError("Different eligibility from transfer study")
        for start, orig in blocks.items():
            keep = {"base": True}
            if group in ("target", "field"):
                keep = masks(key, meta["sha256"], reuse, start)
            for variant, eligible in keep.items():
                if eligible:
                    pair = counts.setdefault(group+"/"+variant, [0, 0])
                    pair[0] += 1
                    pair[1] += int(orig["alarm"])
            if orig["alarm"]:
                chosen = peak(y[start:start+N])
                if chosen["lag"] != orig["lag"] or not chosen["alarm"]:
                    raise ValueError("Changed delay measurement")
                result = inspect(y, start, chosen, other)
                summaries[group].append(result)
                others = [dict(lag=r["lag"], score=r["strength"], alarm=r["alarm"])
                          for s, r in blocks.items() if s != start]
                repeats = [p for p in others if matches(chosen, p)]
                alarms.append(dict(key=key, group=group, detail=detail, start_s=start/SR,
                                   keep=keep, **chosen, **result, disjoint=len(others),
                                   other_matching_peaks=len(repeats),
                                   other_matching_alarms=sum(p["alarm"] for p in repeats)))
            if group == "human":
                # Whole-file treatment includes pre-window history. This is a
                # second transfer design, distinct from window-local injection.
                lag = clip["blocks"][str(start)]["static"]["expected"]
                for level, gain in (("static", vt.GAIN), ("weak", .25)):
                    z = va.reflect(y, lag, gain)
                    chosen = peak(z[start:start+N])
                    pair = counts.setdefault("injected/"+level, [0, 0])
                    pair[0] += 1
                    pair[1] += int(chosen["alarm"] and abs(chosen["lag"]-lag) <= TOL)
                    if chosen["alarm"]:
                        summaries["injected/"+level].append(inspect(z, start, chosen))
    if visited != set(prior["clips"]):
        raise ValueError("Missing sources")
    result = dict(counts=counts, alarms=alarms, summaries={k: collect(v) for k, v in summaries.items()},
                  pulses=repeated_pulses(), threshold=CUT, bands_hz=BANDS,
                  scripts={p.name: vt.digest(p) for p in map(Path, (__file__, vt.__file__, va.__file__,
                                                                 ri.__file__, dp.__file__))},
                  inputs={p.name: vt.digest(p) for p in (index_file, source)},
                  scope="Descriptive support after selection. Counts are eligible and alarmed "
                        "windows, or eligible and correctly localized for injected treatment. "
                        "Offsets include the index window and may cross reuse spans. Channels, "
                        "offsets and repeated file windows are not independent confirmations.",
                  elapsed_s=round(time.perf_counter()-begin, 3))
    va.save(va.DEST/"lag_support.json", result)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", action="store_true", required=True)
    parser.parse_args()
    result = run()
    print(result["counts"])
    print(result["pulses"])
    print("Elapsed seconds", result["elapsed_s"])
