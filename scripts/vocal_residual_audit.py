"""CPU diagnostic for low-variance attraction in field residual matching.

Run python -B scripts/vocal_residual_audit.py after vocal_reuse_index.py.
Compare the strict T5 x T9 search to an order-free dispersion baseline and
three normalization checks. These are pair ranks, not ranks among 576 time
orders. Four channel combinations are sensitivity tests on the same clips.
"""
import hashlib
import json

import numpy as np

from vocal_field_order import A, B, HALF, INDEX, features
from vocal_native_check import native, SR as NATIVE_SR
from vocal_phrase import distances, FRAME, WIDTH, mel_filters
from vocal_scan import OUT, SR
from vocal_short_replays import load_audio, read_csv

DEST = OUT/"residual_audit.json"
AXES = {"window": (1, 2), "band": (1,), "frame": (2,)}


def dispersion(x):
    """Mean squared residual magnitude per band, averaged over frames."""
    return np.mean(x*x, axis=(1, 2))


def rescale(x, mode):
    if mode == "raw":
        return x
    denom = np.sqrt(np.mean(x*x, axis=AXES[mode], keepdims=True))
    if np.any(denom < 1e-12):
        raise ValueError("Constant components require separate review")
    return x/denom


def argmin(d):
    i, j = np.unravel_index(np.argmin(d), d.shape)
    return int(i), int(j)


def cost_audit(x, y, query, anchors):
    """The baseline selects the lowest-variance clip on each track."""
    baseline = dispersion(x)[:, None]+dispersion(y)[None, :]
    def pair(idx):
        i, j = idx
        return [query[i], anchors[j]]
    result = {}
    raw = distances(x, y)
    idx = argmin(raw)
    for mode in ("raw", *AXES):
        d = raw if mode == "raw" else distances(rescale(x, mode), rescale(y, mode))
        corr = None
        if np.std(d) > 0 and np.std(baseline) > 0:
            corr = float(np.corrcoef(baseline.ravel(), d.ravel())[0, 1])
        result[mode] = dict(winner=pair(argmin(d)), cost=float(d.min()),
                            raw_winner_rank=int(np.sum(d <= d[idx]+1e-9)),
                            dispersion_pearson=corr)
    return dict(pairs=int(raw.size), dispersion_winner=pair(argmin(baseline)),
                methods=result)


def db(p):
    return 10*np.log10(np.maximum(p, 1e-30))


def diagnostics(clips, spectrum):
    frames = clips.reshape(len(clips), WIDTH, FRAME)
    level = (frames**2).mean(2)
    power = abs(np.fft.rfft(frames*np.hanning(FRAME)))**2
    hz = np.fft.rfftfreq(FRAME, 1/SR)
    mid = power[:, :, (hz >= 300) & (hz < 800)].sum((1, 2))
    fraction = mid/np.maximum(1e-20, power.sum((1, 2)))
    mel = power @ mel_filters().T
    floor = np.maximum(1e-20, mel.max((1, 2), keepdims=True)*1e-6)
    residual = np.sqrt(dispersion(spectrum))
    return [dict(mean=float(x.mean()), peak=float(abs(x).max()),
                 rms_dbfs=float(db(level[i].mean())),
                 sd_frame_db=float(np.std(db(level[i]))),
                 fraction_300_800=float(fraction[i]),
                 floored_bands=int(np.sum(mel[i] < floor[i])),
                 residual_rms=float(residual[i]),
                 residual_rms_rank=int(np.sum(residual <= residual[i]+1e-9)))
            for i, x in enumerate(clips)]


def prepare(row, centers):
    """Extract channel diagnostics and native stereo consistency checks."""
    z = native(row)
    clips, residuals, metadata = [], [], []
    channels = [int(row["selected_channel"]) ^ alt for alt in range(2)]
    for ch in channels:
        y = load_audio(row, ch)
        ii = [round(t*SR) for t in centers]
        if any(p < HALF or p+HALF > len(y) for p in ii):
            raise ValueError("Stale center")
        x = np.stack([y[p-HALF:p+HALF] for p in ii]).astype(float)
        clips.append(x)
        residuals.append(features(x)["residual"])
        metadata.append(diagnostics(x, residuals[-1]))
    windows = []
    for i, t in enumerate(centers):
        p, h = round(t*NATIVE_SR), 4*NATIVE_SR//10
        if p < h or p+h > len(z):
            raise ValueError("Incomplete native window")
        left, right = z[p-h:p+h].astype(float).T
        side = (left-right).reshape(8, -1)
        corr = None
        if min(np.std(x[i]) for x in clips) > 0:
            corr = float(np.corrcoef(clips[0][i], clips[1][i])[0, 1])
        windows.append(dict(center_s=t, primary=metadata[0][i], alternate=metadata[1][i],
                            stereo_r=corr,
                            native_equal_fraction=float(np.mean(left == right)),
                            native_near_full_scale=int(np.sum(abs(z[p-h:p+h]) >= .999)),
                            native_side_dbfs_100ms=[float(db(np.mean(a*a))) if a.any() else None
                                                    for a in side]))
    return residuals, dict(channels=channels, windows=windows)


def run():
    index = json.loads(INDEX.read_text())
    rows = {r["id"]: r for r in read_csv(OUT/"inventory.csv")}
    residuals, reports, centers = {}, {}, {}
    for key in (A, B):
        if index["hashes"][key] != rows[key]["sha256"]:
            raise ValueError("Stale index")
        centers[key] = index["tracks"][key]["strict"]["centers"]
        residuals[key], reports[key] = prepare(rows[key], centers[key])
    tests = []
    for u, v in ((0, 0), (1, 1), (0, 1), (1, 0)):
        result = cost_audit(residuals[A][u], residuals[B][v], centers[A], centers[B])
        tests.append(dict(query_alt=bool(u), anchor_alt=bool(v), **result))
        print(u, v, result["dispersion_winner"], result["methods"]["raw"],
              "rescaled ranks", [result["methods"][k]["raw_winner_rank"] for k in AXES])
    obj = dict(index_sha256=hashlib.sha256(INDEX.read_bytes()).hexdigest(),
               tracks=reports, tests=tests,
               limits="Pair ranks only. Strict 800 ms windows may overlap. "
                      "Normalization can promote weak or noisy components. "
                      "Equal samples and near-full-scale counts are diagnostics, "
                      "not evidence of source identity or clipping.")
    DEST.write_text(json.dumps(obj, indent=2, allow_nan=False)+"\n", encoding="utf8")


if __name__ == "__main__":
    run()
