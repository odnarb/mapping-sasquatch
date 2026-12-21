"""Search for short editorial reuse missed by multi-second fingerprints.

Run after vocal_queue_audit.py. This scans 400 ms cores at multiple speeds,
then verifies their entire 800 ms contexts at 16 kHz. All outputs stay local.
An accepted event suggests common waveforms, not direction of reuse.
Example: python -B scripts/vocal_short_replays.py --workers 3
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import json
from pathlib import Path
import time

import numpy as np

from vocal_scan import OUT, ROOT, SR, decode

DEST = OUT/"short_replays"
HALF = int(.4*SR)
LOW = 2000
HALF_CORE = LOW//5
SPEEDS = np.linspace(.985, 1.015, 13)
CHUNK = 65536
COARSE = .42
TOP = 4


def read_csv(path):
    with path.open(encoding="utf8", newline="") as stream:
        return list(csv.DictReader(stream))


def down(y):
    # Approximate low-pass for discovery only. Keep the same sampling phase
    # for both input windows and reference tracks.
    steps = SR//LOW
    k = np.arange(-48, 49)
    kernel = np.sinc(1700*k/SR)*np.hanning(len(k))
    z = np.convolve(y, kernel/kernel.sum(), "same")[::steps]
    return z - np.convolve(z, np.ones(11)/11, "same")


def templates(y, speeds=SPEEDS):
    # Stretch the core only. Keep the 400 ms reference interval fixed.
    t = np.arange(-HALF_CORE, HALF_CORE)
    x = np.array([np.interp(len(y)//2+t/s, np.arange(len(y)), y) for s in speeds])
    x -= x.mean(axis=1, keepdims=True)
    norm = np.linalg.norm(x, axis=1, keepdims=True)
    return x/np.maximum(norm, 1e-10)


def fast_candidates(bank, reference, blocked=None, speeds=SPEEDS, chunk=CHUNK):
    """For each template and speed, retrieve the strongest match in each tile.

    Overlap the tiles by n-1 samples to avoid missing boundary-spanning hits.
    Keep a small number of distinct offsets per source for full-rate review.
    """
    q, k, n = bank.shape
    if k != len(speeds) or chunk < n:
        raise ValueError("Bad bank or FFT length")
    found = [[] for _ in range(q)]
    valid_len = chunk-n+1
    # Bound FFT bank memory. Reuse each block of template spectra across
    # tiles within one track. Blocks carry all speeds for a query.
    z = np.asarray(reference, float)
    tiles = []
    for j in range(0, len(z)-n+1, valid_len):
        y = z[j:j+chunk]
        cs = np.cumsum(np.r_[0., y])
        sq = np.cumsum(np.r_[0., y*y])
        ss = (sq[n:]-sq[:-n]) - (cs[n:]-cs[:-n])**2/n
        inv = np.where(ss > n*1e-8, 1/np.sqrt(np.maximum(1e-20, ss)), 0.)
        tiles.append((j, np.fft.rfft(y, chunk), inv))
    for i in range(0, q, 4):
        fft = np.fft.rfft(bank[i:i+4], chunk, axis=2).conj()
        for j, target, inv in tiles:
            dots = np.fft.irfft(fft*target, chunk, axis=2)[:, :, :len(inv)]
            dots *= inv
            if blocked is not None:
                for row, center in enumerate(blocked[i:i+len(fft)]):
                    if center is not None:
                        h = round(center*LOW)-j-n//2
                        dots[row, :, max(0, h-int(.82*LOW)):max(0, h+int(.82*LOW)+1)] = 0.
            idx = np.abs(dots).argmax(axis=2)
            values = np.take_along_axis(dots, idx[:, :, None], axis=2)[:, :, 0]
            for a, b in zip(*np.where(np.abs(values) >= COARSE)):
                found[i+a].append((float(values[a,b]), (j+int(idx[a,b])+n//2)/LOW, float(speeds[b])))
    for i, rows in enumerate(found):
        chosen = []
        for r in sorted(rows, key=lambda item: -abs(item[0])):
            if all(abs(r[1]-v[1]) >= .2 for v in chosen):
                chosen.append(r)
            if len(chosen) == TOP:
                break
        found[i] = chosen
    return found


def corr(x, y):
    """Pearson r on last axis, set quiet blocks to zero."""
    xx = x-x.mean(axis=-1, keepdims=True)
    yy = y-y.mean(axis=-1, keepdims=True)
    a, b = (xx**2).sum(axis=-1), (yy**2).sum(axis=-1)
    norm = np.sqrt(a*b)
    return np.where(np.minimum(a, b) > x.shape[-1]*1e-9,
                    (xx*yy).sum(axis=-1)/np.maximum(norm, 1e-15), 0.)


def high(y):
    # Independent high-frequency check, only for final candidate.
    spec = np.fft.rfft((y-y.mean())*np.hanning(len(y)))
    hz = np.fft.rfftfreq(len(y), 1/SR)
    spec[(hz < 1100) | (hz > 5000)] = 0.
    return np.fft.irfft(spec, len(y))


def refine(query, reference, candidate):
    """Choose alignment from the central 400 ms. Verify flanks separately."""
    coarse_r, t, speed = candidate
    center = t*SR
    # Reject partial contexts, including fits that could touch an edge.
    if center-HALF*1.02 < 0 or center+HALF*1.02 >= len(reference):
        return None
    axis = np.arange(-HALF, HALF)
    y = np.asarray(reference, float)
    x = np.asarray(query, float)
    if len(x) != len(axis):
        raise ValueError("Need full 800 ms query")
    def sample(c, s, offsets):
        p = c + s*offsets
        ix = np.floor(p).astype(int)
        return y[ix] + (p-ix)*(y[ix+1]-y[ix])

    # Two stages with successively smaller steps. Score decimated pairs
    # during alignment only. Final measurements use all samples.
    for drift, delay, stride in [(.00025, 1., 4), (.00005, .25, 2)]:
        offsets = np.arange(-HALF//2, HALF//2, stride)
        s, c = np.meshgrid(speed + np.arange(-7, 8)*drift, center+np.arange(-6, 7)*delay)
        values = sample(c.ravel()[:, None], s.ravel()[:, None], offsets)
        best = int(np.argmax(abs(corr(x[HALF+offsets], values))))
        speed, center = float(s.ravel()[best]), float(c.ravel()[best])
    aligned = sample(center, speed, axis)
    r = float(corr(x, aligned))
    sign = 1 if r >= 0 else -1
    quarters = corr(x.reshape(4, -1), aligned.reshape(4, -1))*sign
    high_r = float(corr(high(x), high(aligned)))*sign
    consistent = abs(r) >= .75 and np.min(quarters) >= .45
    return dict(coarse=round(coarse_r, 5), reference_center=round(center/SR, 7),
                speed=round(speed, 6), full_r=round(r, 6),
                aligned_quarters=quarters.round(5).tolist(), high_r=round(high_r, 5),
                coherent=bool(consistent), verified=bool(consistent and high_r >= .5))


def material():
    inventory = read_csv(OUT/"inventory.csv")
    audit = json.loads((OUT/"segments/queue_audit.json").read_text())["field"]["tracks"]
    # Include known positive checks from the first listed span per release
    # pair. Positive checks are retrieved against their partner file only.
    known = {}
    path_key = {str((ROOT/r["path"]).as_posix()): r["id"] for r in inventory}
    for row in read_csv(OUT/"overlap.csv"):
        a, b = (path_key[row["file_"+k]] for k in "ab")
        if (a, b) in known:
            continue
        at, bt = [(float(row[k+"_start_s"])+float(row[k+"_end_s"]))/2 for k in "ab"]
        known[a, b] = (at, bt)
    queries = []
    for r in inventory:
        name = r["id"]
        if name not in audit and not any(a == name for a,b in known):
            continue
        y = load_audio(r, int(r["selected_channel"]))
        requests = [(w["center_s"], None, None) for w in audit.get(name, {}).get("windows", [])
                    if w["passes_mask"]]
        requests.extend((at, b, bt) for (a,b),(at,bt) in known.items() if a == name)
        for t, check, expected in requests:
            p = round(t*SR)
            clip = y[p-HALF:p+HALF].astype(float)
            if len(clip) != 2*HALF:
                raise ValueError("Out of bounds")
            queries.append((dict(source=name, center=t, check=check, expected=expected),
                            clip, templates(down(clip))))
    return inventory, queries


def load_audio(r, channel):
    path = ROOT/r["path"]
    path.resolve().relative_to(ROOT.resolve())
    if hashlib.sha256(path.read_bytes()).hexdigest() != r["sha256"]:
        raise ValueError("Stale source: "+r["id"])
    return decode(path, channel)


def search(r, queries, alt):
    name = r["id"]
    channel = int(r["selected_channel"])
    if alt:
        channel = 1-channel
    eligible = [(k, clip, bank) for k,clip,bank in queries if k["check"] in (name, None)]
    y = load_audio(r, channel)
    mask = [k["center"] if k["source"] == name else None for k,_,_ in eligible]
    peaks = fast_candidates(np.stack([b for _,_,b in eligible]), down(y), mask)
    proposals = []
    for (k,clip,_), hits in zip(eligible, peaks):
        for hit in hits:
            result = refine(clip, y, hit)
            if result is not None:
                proposals.append(dict(**k, **result, reference=name, channel=channel))
    return dict(reference=name, channel=channel, seconds=len(y)/SR, probes=len(eligible),
                positives=[k for k,_,_ in eligible if k["check"]], proposals=proposals)


def run(workers, alternate, only):
    start = time.monotonic()
    DEST.mkdir(parents=True, exist_ok=True)
    inventory, queries = material()
    print("Queries", len(queries), "known", sum(bool(x[0]["check"]) for x in queries), flush=True)
    jobs = [r for r in inventory if (not only or r["id"] in only)
            and (not alternate or int(r["channels"]) == 2)]
    if not jobs:
        raise ValueError("No matching tracks")
    def work(r):
        obj = search(r, queries, alternate)
        output = DEST/(r["id"]+("_alt" if alternate else "_primary")+".json")
        output.write_text(json.dumps(obj, indent=2, allow_nan=False)+"\n", encoding="utf-8")
        flags = [p for p in obj["proposals"] if p["verified"]]
        print(r["id"], len(obj["proposals"]), len(flags), "positive hits",
              sum(x["check"] is not None for x in flags), round(time.monotonic()-start, 2), flush=True)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(work, sorted(jobs, key=lambda r: -float(r["seconds"]))))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workers", type=int, choices=range(1, 5), default=2)
    p.add_argument("--alternate", action="store_true")
    p.add_argument("--only", nargs="+")
    args = p.parse_args()
    run(args.workers, args.alternate, args.only)
