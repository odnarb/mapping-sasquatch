"""Screen for two moving harmonic series, then pressure-test the screen.

Run python -B scripts/vocal_dual_pitch.py for synthetic controls only.
Use --local after vocal_scan, vocal_overlap and vocal_selfcheck to add local
field recordings, known voices and in-memory mixtures. No audio is written.
Labels describe spectral structure only. Echo, overlap, processing and one
nonlinear source remain possible explanations. There is no caller inference.

Background: https://pmc.ncbi.nlm.nih.gov/articles/PMC11966163/ and
https://labrosa.ee.columbia.edu/~dpwe/papers/Klap06-multif0.pdf .
This is a custom screening rule, not a replication of either paper.
"""
import argparse
from collections import defaultdict
import hashlib
import json
import time

import numpy as np

from vocal_scan import SR, OUT, ROOT, decode, metrics
from vocal_segments import external, masks, rows


DEST = OUT/"dual_pitch"
WINDOW, HOP, FFT = 1024, 320, 4096
LOW, HIGH = 80, 800
TAPER = np.hanning(WINDOW)
MIN_FRAMES = 8
MAX_STEP = 90.0
MIN_SPAN, MIN_RATIO = 60.0, 100.0
MAX_HARMONIC = 8


def series(freq, amps):
    """Propose F0 from a fundamental or second harmonic. Refine by median."""
    seeds = np.r_[freq, freq / 2]
    f = seeds[(seeds >= LOW) & (seeds <= HIGH)]
    if not len(f):
        return []
    for step in range(2):
        order = np.rint(freq/f[:, None]).astype(int)
        err = abs(freq - order*f[:, None])
        tolerance = np.minimum(np.maximum(7.5, freq*.008), np.minimum(20, f[:, None]*.2))
        ok = (order >= 1) & (order <= MAX_HARMONIC) & (err <= tolerance)
        if not step:
            keep = ok.sum(1) >= 3
            if not keep.any():
                return []
            obs = np.where(ok[keep], freq / np.maximum(1, order[keep]), np.nan)
            f = np.nanmedian(obs, axis=1)
    found = []
    for pitch, orders, matches, error in zip(f, order, ok, err):
        if not LOW <= pitch <= HIGH or matches.sum() < 3:
            continue
        # Count a harmonic only once even if two peaks flank it.
        idx = np.flatnonzero(matches)
        if len(set(orders[idx])) != len(idx):
            for h in set(orders[idx]):
                ties = idx[orders[idx] == h]
                matches[ties] = False
                matches[ties[error[ties].argmin()]] = True
        h = orders[matches]
        if len(h) < 3 or h.min() > 2 or np.gcd.reduce(h) != 1:
            continue
        found.append((float(amps[matches].sum()), float(pitch), matches))
    best = []
    for item in sorted(found, key=lambda x: -x[0]):
        if all(abs(item[1]/p-1) > .02 for _, p, _ in best):
            best.append(item)
    return best


def pair(freq, amps):
    """One best pair or None. Reject subsets of a single harmonic grid."""
    if len(freq) < 6:
        return None
    amps = amps / amps.sum()
    models = series(freq, amps)
    best, result = 0., None
    for j, (s1, p, a) in enumerate(models):
        for s2, q, b in models[j+1:]:
            if min(s1, s2) < .16 or max(p, q)/min(p, q) < 1.12:
                continue
            if min((a & ~b).sum(), (b & ~a).sum()) < 3:
                continue
            union = float(amps[a | b].sum())
            if union < .66 or union <= best or union-max(s1, s2) < .16:
                continue
            # Check whether a single pitch or a common submultiple accounts
            # for nearly all the same energy, even above the 8th harmonic.
            f = np.array([p, q])[:, None] / np.arange(1, 5)
            f = f[f >= 40][:, None]
            h = np.rint(freq/f)
            tol = np.minimum(np.maximum(7.5, freq*.008), np.minimum(20, f*.2))
            single = (h >= 1) & (h <= 32) & (np.abs(freq - h*f) <= tol)
            if (single @ amps).max() >= union-.12:
                continue
            best = union
            result = (min(p, q), max(p, q), union)
    return result


def estimate(y):
    """Short-time spectral peaks with log-magnitude parabolic interpolation."""
    if y.ndim != 1 or len(y) < WINDOW or not np.isfinite(y).all():
        raise ValueError("Expected finite mono audio at 16 kHz, at least 64 ms")
    frames = np.lib.stride_tricks.sliding_window_view(y, WINDOW)[::HOP]
    track = np.zeros((len(frames), 3))
    hz = np.fft.rfftfreq(FFT, 1/SR)
    allowed = (hz[1:-1] > 65) & (hz[1:-1] < 4700)
    for start in range(0, len(frames), 256):
        x = frames[start:start+256]
        mag = np.abs(np.fft.rfft((x-x.mean(1, keepdims=True))*TAPER, FFT))
        active = np.mean(x*x, axis=1) > 10**(-75/10)
        mid = mag[:, 1:-1]
        band = mid[:, allowed]
        strong = np.maximum(band.max(1)*10**(-28/20), np.median(band, axis=1)*10**(17/20))
        marks = (mid > mag[:, :-2]) & (mid >= mag[:, 2:]) & allowed & (mid >= strong[:, None])
        for j in np.flatnonzero(active & (marks.sum(1) >= 6)):
            idx = np.flatnonzero(marks[j]) + 1
            idx = idx[np.argsort(-mag[j, idx], kind="stable")[:24]]
            left, center, right = np.log(mag[j, idx + np.arange(-1, 2)[:, None]]+1e-15)
            offset = .5*(left-right)/np.minimum(-1e-12, left-2*center+right)
            fit = pair((idx+offset)*SR/FFT, mag[j, idx])
            if fit:
                track[start+j] = fit
    return track


def runs(track, spans=()):
    """Require continuity and motion in both tracks plus changing ratio."""
    valid = np.flatnonzero(track[:, 0] > 0)
    if not len(valid):
        return []
    cents = 1200*np.log2(track[valid, :2])
    jump = np.abs(np.diff(cents, axis=0)).max(axis=1) > MAX_STEP
    cut = np.flatnonzero((np.diff(valid) > 1) | jump) + 1
    events = []
    for idx in np.split(valid, cut):
        if len(idx) < MIN_FRAMES:
            continue
        c = 1200*np.log2(track[idx, :2])
        motion = np.ptp(c, axis=0)
        ratio = np.ptp(c[:, 1]-c[:, 0])
        if min(motion) < MIN_SPAN or ratio < MIN_RATIO:
            continue
        a = float(idx[0]*HOP/SR)
        b = float((idx[-1]*HOP+WINDOW)/SR)
        events.append(dict(start_s=a, end_s=b, frames=len(idx),
                           replay=any(a < right and b > left for left, right in spans),
                           span_cents=motion.round(1).tolist(), ratio_span_cents=round(float(ratio), 1),
                           trace_hz=track[idx, :2].round(2).tolist(),
                           min_fraction=round(float(track[idx, 2].min()), 4)))
    return events


def screen(y, spans=(), truth=None):
    track = estimate(y)
    events = runs(track, spans)
    report = dict(seconds=len(y)/SR, frames=len(track),
                  paired=int((track[:, 0] > 0).sum()), runs=len(events),
                  outside_replays=sum(not e["replay"] for e in events), events=events)
    if truth is not None:
        centers = np.arange(len(track))*HOP + WINDOW//2
        expected = np.sort(truth[centers], axis=1)
        hit = (np.abs(1200*np.log2(np.maximum(track[:, :2], 1)/expected)) <= 50).all(1)
        report["pair_hits"] = int(hit.sum())
        for e in events:
            start = round(e["start_s"]*SR/HOP)
            e["pair_hits"] = int(hit[start:start+e["frames"]].sum())
        report["localized"] = any(e["pair_hits"] >= .8*e["frames"] for e in events)
    return report

def harmonic(f, phase, missing=False, octave=False):
    cycles = 2*np.pi*np.cumsum(f)/SR
    h = np.array([1, 2, 4, 8]) if octave else np.arange(2 if missing else 1, 9)
    tones = np.sin(cycles[:, None]*h + phase[h-1])/h**.80
    y = tones.sum(1)
    return y/np.std(y)


def synthetic(seed):
    """Paired conditions at identical pitches and phases within each seed."""
    rng = np.random.default_rng(seed)
    t = np.arange(round(SR*1.2))/SR
    rise = rng.uniform(130, 165)*(1+.27*t)
    fall = rng.uniform(275, 340)*(1-.15*t)
    vib = rng.uniform(150, 210)*(1+.04*np.sin(2*np.pi*5*t))
    phase, phase2 = rng.uniform(-np.pi, np.pi, size=(2, 8))
    a, b = harmonic(rise, phase), harmonic(fall, phase2)
    v = harmonic(vib, phase)
    crossing = rng.uniform(220, 250)*(1-.34*t)
    harmonic_cross = harmonic(crossing, phase2)
    noise = rng.standard_normal(len(t))
    echo = np.zeros_like(v)
    lag = round(.110*SR)
    echo[lag:] = v[:-lag]
    single = dict(
        octave=harmonic(rise, phase, octave=True), basic=a,
        missing=harmonic(rise, phase, missing=True),
        vibrato=v, tremolo=v*(1+.9*np.cos(2*np.pi*36*t)),
        clipped=np.clip(a, -.45, .45), echo=v+.7*echo,
        stepped=np.where(t < .6, a, b), noisy=a+noise, white=noise,
        harmonic_lock=a+harmonic(rise*2, phase2),
        parallel_lock=a+harmonic(rise*1.71, phase2))
    for name, y in single.items():
        yield name, y/np.max(np.abs(y)), None
    for name, second, f in (("dual_clean", b, fall),
                            ("dual_weak", .25*b, fall),
                            ("dual_cross", harmonic_cross, crossing),
                            ("dual_missing", harmonic(fall, phase2, missing=True), fall),
                            ("dual_noisy", b+np.sqrt(2)*noise, fall)):
        mix = a+second
        yield name, mix/np.max(abs(mix)), np.column_stack((rise, f))


def benchmark(n=12):
    trials = defaultdict(list)
    for seed in range(2030, 2030+n):
        for name, y, truth in synthetic(seed):
            trials[name].append(screen(y, truth=truth))
    output = {}
    for name, r in trials.items():
        item = dict(clips=len(r), flags=sum(x["runs"] > 0 for x in r),
                    frames=sum(x["frames"] for x in r), paired=sum(x["paired"] for x in r))
        if "localized" in r[0]:
            item.update(localized=sum(x["localized"] for x in r),
                        pair_hits=sum(x["pair_hits"] for x in r))
        output[name] = item
    return output


def delayed_source(seed, delay_ms, gain):
    """A single sweeping pitch plus an exact attenuated copy at a fixed lag."""
    rng = np.random.default_rng(seed)
    t = np.arange(round(SR*1.2))/SR
    pitch = rng.uniform(175, 230)*(1+.20*np.sin(2*np.pi*1.15*t))
    dry = harmonic(pitch, rng.uniform(0, 2*np.pi, 8))
    lag = round(delay_ms*SR/1000)
    signal = dry.copy()
    signal[lag:] += gain*dry[:-lag]
    return signal/np.max(abs(signal))


def echo_stress():
    """Exploratory delay sweep after first results. No field room model."""
    results = []
    for delay in (100, 200, 300, 400):
        for gain in (.5, .9):
            count = sum(bool(screen(delayed_source(seed, delay, gain))["runs"])
                        for seed in range(3100, 3112))
            results.append(dict(delay_ms=delay, gain=gain, clips=12, flags=count))
    return results


def dry_check(a, b, events):
    """Check estimated mixed pitches against each unmixed autocorrelation.

    This is agreement between two methods. Neither supplies gold labels.
    The dry threshold is an exploratory descriptive check, not a fitting rule.
    """
    x, y = (metrics(np.lib.stride_tricks.sliding_window_view(z, WINDOW)[::HOP])
            for z in (a, b))
    ref = np.sort(np.column_stack((x[:, 2], y[:, 2])), axis=1)
    ok = ((x[:, 3] >= .8) & (y[:, 3] >= .8) & (abs(x[:, 0]-y[:, 0]) <= 12)
          & (ref[:, 0] >= LOW) & (ref[:, 1] <= HIGH) & (ref[:, 1] >= 1.12*ref[:, 0]))
    for e in events:
        i = round(e["start_s"]*SR/HOP)
        region = slice(i, i+e["frames"])
        err = np.abs(1200*np.log2(e["trace_hz"]/np.maximum(1, ref[region])))
        e["agrees_with_dry_frames"] = int((ok[region] & (err <= 50).all(1)).sum())
    return dict(eligible_frames=int(ok.sum()),
                moving_runs=len(runs(np.column_stack((ref*ok[:, None], ok)))))


def matched_both(selected, other):
    """Independent-channel corroboration is a sensitivity check only."""
    for e in selected:
        e["other_matches"] = False
        for v in other:
            left = max(e["start_s"], v["start_s"])
            i = round((left-e["start_s"])*SR/HOP)
            j = round((left-v["start_s"])*SR/HOP)
            n = min(e["frames"]-i, v["frames"]-j)
            if n >= MIN_FRAMES:
                a, b = np.array(e["trace_hz"][i:i+n]), np.array(v["trace_hz"][j:j+n])
                close = (np.abs(1200*np.log2(a/b)) <= 50).all(axis=1)
                if close.mean() >= .8 and not v["replay"]:
                    e["other_matches"] = True


def local():
    """Read recordings in place, skipping mixed and alternate sources."""
    results = {}
    spans = masks(OUT)
    for row in rows(OUT/"inventory.csv"):
        if row["role"] not in ("target", "comparison", "field"):
            continue
        key, path = row["id"], ROOT/row["path"]
        path.resolve().relative_to(ROOT.resolve())
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != row["sha256"]:
            raise ValueError("Inventory digest mismatch: "+key)
        channel = int(row["selected_channel"])
        e = screen(decode(path, channel), spans[key]+spans[path])
        e.update(group=row["role"], channel=channel, sha256=digest)
        if int(row["channels"]) == 2:
            other = screen(decode(path, 1-channel), spans[key]+spans[path])
            matched_both(e["events"], other["events"])
            e["other_channel"] = other
        results[key] = e
    # Public voice controls from the existing private research collection.
    # Ignore missing optional examples. Do not change originals or save mixes.
    extra = [(p.parent.name+"_"+p.stem, p) for p in
             sorted((ROOT/"controls/haida_negatives/hdn").glob("*/*.mp3"))]
    for key, path in [*external(), *extra]:
        group = "synth_speech" if key.startswith("rate") else "human"
        if key in results:
            raise ValueError("Duplicate example key: "+key)
        results[key] = dict(group=group, sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                            **screen(decode(path)))
    for i in range(2, 17):
        keys = [f"{k}_{i:02}" for k in ("hdn", "hax")]
        if not all(k in results for k in keys):
            continue
        a, b = [decode(ROOT/f"controls/haida/{k}/{i:02}.mp3") for k in ("hdn", "hax")]
        size = min(len(a), len(b))
        a, b = a[:size]/a.std(), b[:size]/b.std()
        mix = a+b
        report = screen(mix/np.max(abs(mix)))
        report["dry_check"] = dry_check(a, b, report["events"])
        results[f"mix_{i:02}"] = dict(group="human_mix", inputs=keys, **report)
    return results


def summarize(results):
    by_group = defaultdict(list)
    for r in results.values():
        by_group[r["group"]].append(r)
    return {k: dict(clips=len(rr), flags=sum(r["runs"] > 0 for r in rr),
                    seconds=round(sum(r["seconds"] for r in rr), 3),
                    **{f: sum(r[f] for r in rr) for f in ("frames", "paired", "runs", "outside_replays")})
            for k, rr in by_group.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", action="store_true")
    args = parser.parse_args()
    start = time.perf_counter()
    DEST.mkdir(parents=True, exist_ok=True)
    report = dict(synthetic=benchmark(), seeds=[2030, 2041],
                  exploratory_echo=echo_stress(), echo_seeds=[3100, 3111],
                  method="At least three private partials per track, sustained and changing ratio.",
                  limits="No speaker or species attribution. Clip flags are exploratory. "
                         "Echo, signal mixing, processing, noise and harmonics can mislead.")
    print(json.dumps(report["synthetic"], indent=2), flush=True)
    if args.local:
        report["recordings"] = local()
        report["summary"] = summarize(report["recordings"])
        print(json.dumps(report["summary"], indent=2))
    duration = round(time.perf_counter()-start, 3)
    report["runtime_s"] = duration
    print("Elapsed seconds", duration)
    name = "screen.json" if args.local else "synthetic.json"
    (DEST/name).write_text(json.dumps(report, indent=2, allow_nan=False)+"\n", encoding="utf-8")


if __name__ == "__main__":
    main()
