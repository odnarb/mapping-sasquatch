"""Paired direction audit with real disjoint windows on the refined queue.

Run after vocal_refined_queue.py. Explicitly compute all four orientations.
The reference metric weights diagonal destinations twice, so reversing
both inputs can change its value. Repeat selection after every draw.
Channels share all assignments. No clipping, listener data or waveform export.

The time-reversal assumption is dubious for natural onsets, offsets and
peak selection. These are descriptive sensitivity checks, not significance.
Each ablation is exploratory and changes the matching geometry.
"""
import json

import numpy as np

import vocal_phase_null as phase
import vocal_transfer_power as power

DEST = phase.OUT/"block_orientation.json"
DRAWS = 8192
SEED = 13206715
TOL = 1e-9
CLOCKS = ("anchors", "events", "bouts", "tracks", "album")


def group_ids(q, a, mode):
    """Labels are (track, center_seconds) in file order. Both sides disjoint."""
    n = len(q)
    if mode == "events":
        ids = np.arange(n+len(a))
    elif mode == "anchors":
        ids = np.r_[np.zeros(n, int), 1+np.arange(len(a))]
    elif mode == "album":
        ids = np.r_[np.zeros(n, int), np.ones(len(a), int)]
    elif mode in ("tracks", "bouts"):
        ids = []
        last, time, group = None, None, -1
        for name, t in list(q)+list(a):
            if last != name or (mode == "bouts" and t > time+1.6+1e-7):
                group += 1
            ids.append(group)
            last, time = name, t
        ids = np.asarray(ids)
    else:
        raise ValueError("Unknown event grouping")
    return ids[:n], ids[n:]


def assignments(groups, seed=SEED, draws=DRAWS, anchors_only=False):
    """Retain the global reversal except when holding the queries fixed."""
    if groups < 2 or draws < 2:
        raise ValueError("Need at least two clocks and two draws")
    free = groups-int(anchors_only)
    exact = 2**free <= draws
    if exact:
        masks = (np.arange(2**free)[:, None] >> np.arange(free)) & 1
    else:
        rng = np.random.default_rng(seed)
        masks = rng.integers(0, 2, size=(draws, free), dtype=np.int8)
        masks[0] = 0
    return np.pad(masks.astype(bool), ((0, 0), (int(anchors_only), 0))), exact


def distances(q, a):
    """Rows of the orientation bank are FF, FR, RF and RR respectively."""
    return np.stack([phase.reference(x, y) for x in (q, q[:, ::-1]) for y in (a, a[:, ::-1])])


def symmetric(bank):
    """Average each pair with its simultaneous reversal before selection."""
    return (bank+bank[::-1])/2


def contrasts(pair, signs, qi, ai):
    if pair.shape != (4, len(qi), len(ai)):
        raise ValueError("Wrong assignment dimensions")
    rows = np.arange(len(qi))[:, None]
    cols = np.arange(len(ai))
    parts = []
    for i in range(0, len(signs), 256):
        s = signs[i:i+256]
        state = 2*s[:, qi, None]+s[:, None, ai]
        normal = power.statistics(pair[state, rows, cols])
        reverse = power.statistics(pair[state ^ 1, rows, cols])
        parts.append(normal-reverse)
    return np.concatenate(parts)


def ranks(x):
    result = {}
    for k, column in zip(power.METRICS, x.T):
        delta = column-column[0]
        better, ties = int((delta < -TOL).sum()), int((abs(delta) <= TOL).sum())
        result[k] = dict(actual=float(column[0]), better=better, ties=ties,
                         rank=better+ties, proportion=(better+ties)/len(x))
    return result


def evaluate(pairs, qi, ai, seed=SEED, draws=DRAWS, anchors_only=False):
    signs, exact = assignments(int(max(max(qi), max(ai)))+1, seed, draws, anchors_only)
    scores = np.stack([contrasts(pair, signs, qi, ai) for pair in pairs])
    out = dict(assignments=len(signs), exact=exact, clocks=signs.shape[1],
               channels=[ranks(x) for x in scores])
    if len(scores) > 1:
        # A more negative contrast is better. Require both channels to benefit.
        out["worse_channel"] = ranks(scores.max(axis=0))
    return out


def profile(x):
    z = phase.normalize(x["residual"])
    axis = np.linspace(-1., 1., z.shape[2])
    axis /= np.sqrt(np.mean(axis**2))
    return dict(level=x["energy"][:, :, 0]*10/np.log(10),
                variance=np.mean(z*z, axis=2), tilt=np.mean(z*axis, axis=2))


def variants(x):
    z = phase.normalize(x["residual"])
    yield "baseline", z
    unit = z.copy()
    # Alternate unit frame RMS and removal of band offsets.
    for _ in range(32):
        unit /= np.maximum(1e-12, np.sqrt(np.mean(unit*unit, axis=2, keepdims=True)))
        unit -= unit.mean(1, keepdims=True)
    yield "flat_frame_rms", phase.normalize(unit)
    for name, shape, dim in [("remove_tilt", (1, 1, -1), 2), ("remove_slope", (1, -1, 1), 1)]:
        basis = np.linspace(-1., 1., z.shape[dim]).reshape(shape)
        basis /= np.sqrt(np.mean(basis**2))
        yield name, phase.normalize(z-basis*np.mean(z*basis, axis=dim, keepdims=True))
    masked = z.copy()
    masked[:, 16:24] = 0
    yield "mask_center", phase.normalize(masked)
    for name, trajectory in profile(x).items():
        yield name, phase.normalize((trajectory-trajectory.mean(1, keepdims=True))[:, :, None])


def describe(x, i):
    profiles = {k: v[i] for k, v in profile(x).items()}
    level = profiles["level"]
    t = (np.arange(40)-19.5)*.020
    weights = 10**((level-level.max())/10)
    return dict(peak_ms=float(1000*t[level.argmax()]),
                energy_centroid_ms=float(np.average(t*1000, weights=weights)),
                central_excess_db=float(level[16:24].mean()-np.r_[level[:16], level[24:]].mean()),
                slopes_db_per_s=[float(np.polyfit(t[k:k+20], level[k:k+20], 1)[0]) for k in (0, 20)],
                late_minus_early={name: float(v[20:].mean()-v[:20].mean()) for name, v in profiles.items()})


def drop_one(pair, axis):
    """Repeat the full original and reversed searches after each deletion."""
    f, r = pair[:2]
    return np.stack([power.statistics(np.stack([np.delete(x, j, axis=axis)
                                                for j in range(x.shape[axis])]))
                     for x in (f, r)])


def audit(pair, q, a, x, y):
    f, r = pair[:2]
    i, j = (int(v) for v in np.unravel_index(f.argmin(), f.shape))
    c, d = (int(v) for v in np.unravel_index(r.argmin(), r.shape))
    drops = []
    for axis, winner in enumerate((i, j)):
        original, reverse = drop_one(pair, axis)
        result = original-reverse
        drops.append(dict(at_winner=result[winner].tolist(), min=result.min(0).tolist(),
                          max=result.max(0).tolist(), negative=(result < -TOL).sum(0).tolist()))
    return dict(query=q[i], anchor=a[j], query_index=i, anchor_index=j,
                original_best=float(f[i, j]), reversed_same_pair=float(r[i, j]),
                orientation_costs=pair[:, i, j].tolist(),
                simultaneous_change=float(abs(f-pair[3]).max()),
                reversed_best=float(r[c, d]), reversed_query=q[c], reversed_anchor=a[d],
                query_profile=describe(x, i), anchor_profile=describe(y, j),
                drop_query=drops[0], drop_anchor=drops[1])


def run():
    index, digest = phase.source()
    pairs, details, winners = {}, [], {}
    for alt, audio, fields in phase.channels(index):
        q, x = phase.locations(audio, index["tracks"], [phase.A, phase.B], "strict", True)
        a, y = phase.locations(audio, index["tracks"], fields, "strict", True)
        if (len(q), len(a)) != (52, 9):
            raise ValueError("Expected the original packed dimensions")
        for (key, u), (other, v) in zip(variants(x), variants(y)):
            if key != other:
                raise ValueError("Mismatched representations")
            pair = distances(u, v)
            pairs.setdefault(key, []).append(pair)
            f, r = pair[:2]
            i, j = (int(k) for k in np.unravel_index(f.argmin(), f.shape))
            winners.setdefault(key, []).append([i, j])
            if key == "baseline":
                details.append(dict(alternate=alt, **audit(pair, q, a, x, y)))
    pairs["symmetric"] = [symmetric(p) for p in pairs["baseline"]]
    winners["symmetric"] = [list(map(int, np.unravel_index(p[0].argmin(), p[0].shape)))
                            for p in pairs["symmetric"]]
    clocks = {mode: evaluate(pairs["baseline"], *group_ids(q, a, mode),
                             anchors_only=mode == "anchors") for mode in CLOCKS}
    checks = {k: evaluate(pair, *group_ids(q, a, "events")) for k, pair in pairs.items()
              if k != "baseline"}
    obj = dict(index_sha256=digest, seed=SEED, draws=DRAWS, metrics=list(power.METRICS),
               interpretation="Paired sensitivity only. Natural events need not be reversible.",
               details=details, clocks=clocks, checks=checks, winners=winners)
    DEST.write_text(json.dumps(obj, allow_nan=False, indent=2)+"\n", encoding="utf-8")
    for name, row in {**clocks, **checks}.items():
        print(name, row["assignments"], [v["rank"] for v in row["worse_channel"].values()])


if __name__ == "__main__":
    run()
