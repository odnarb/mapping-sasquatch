"""Within-track event mixing after the exploratory phase and packing checks.

Run python -B scripts/vocal_event_rotation.py after vocal_phase_null.py.
Add --synthetic for a separate stress check on matched AR innovations.

The assumed null is invariance under orthogonal transformations of each
track's event axis fixing the all-ones direction. Independent Gaussian
rows with common within-track covariance suffice BEFORE RMS normalization.
This is stronger than exchangeability. Per-window unit RMS, overlap and
heterogeneous events can all violate it. Report descriptive ranks only.

The raw variant preserves every empirical time-band mean and pooled
covariance, including edges and a shared center envelope, but changes
individual RMS. The rescaled variant restores unit RMS at the expense of
the exact moments. Neither generates plausible replacement recordings.
"""
import argparse
import json

import numpy as np

import vocal_phase_null as phase

DEST = phase.OUT/"event_rotation.json"
SYNTHETIC = phase.OUT/"event_bias.json"
SEED = 8712943
METHODS = ("orthogonal", "rescaled")


def helmert(n):
    """Orthonormal basis for the n-dimensional zero-sum hyperplane."""
    if n < 1:
        raise ValueError("Empty group")
    b = np.zeros((n, n-1))
    for k in range(1, n):
        b[:k, k-1] = 1
        b[k, k-1] = -k
        b[:, k-1] /= np.sqrt(k*(k+1))
    return b


def matrices(b, rng, count):
    """Haar orthogonal draws on contrasts, leaving the track mean fixed."""
    n, d = b.shape
    if d == 0:
        return np.ones((count, 1, 1))
    q, r = np.linalg.qr(rng.standard_normal((count, d, d)))
    sign = np.where(np.diagonal(r, axis1=1, axis2=2) < 0, -1., 1.)
    q *= sign[:, None, :]  # correct convention of the triangular factor
    return (b@q)@b.T + 1/n


def rotations(x, groups, seed, rescale, draws=phase.DRAWS):
    """Identity first. Independent streams per track and paired across variants."""
    groups = np.asarray(groups)
    if groups.shape != (len(x),):
        raise ValueError("One group per event required")
    members = [np.flatnonzero(groups == k) for k in np.unique(groups)]
    streams = np.random.SeedSequence(seed).spawn(len(members))
    plans = [(rows, helmert(len(rows)), np.random.default_rng(s)) for rows, s in zip(members, streams)]
    block = phase.block_size(x)
    for i in range(0, draws+1, block):
        n = min(block, draws+1-i)
        y = np.empty((n, *x.shape), dtype=float)
        offset = int(i == 0)
        if offset:
            y[0] = x
        if offset < n:
            for rows, basis, rng in plans:
                transform = matrices(basis, rng, n-offset)
                data = transform@x[rows].reshape(len(rows), -1)
                y[offset:, rows] = data.reshape(n-offset, len(rows), *x.shape[1:])
            if rescale:
                batch = y[offset:].reshape(-1, *x.shape[1:])
                batch[:] = phase.normalize(batch)
        yield y


def scores(q, a, groups, seed, check=None):
    return {k: phase.search(rotations(q, groups, seed, k == "rescaled"), a, check) for k in METHODS}


def run():
    index, digest = phase.source()
    tracks = index["tracks"]
    rows = []
    for alt, audio, fields in phase.channels(index):
        plans = [("within", [phase.A], [phase.B], True),
                 ("across", [phase.A, phase.B], fields, True),
                 ("within", [phase.A], [phase.B], False)]
        for comparison, left, right, packed in plans:
            qlabels, x = phase.locations(audio, tracks, left, "strict", packed)
            _, y = phase.locations(audio, tracks, right, "strict", packed)
            q, a = phase.normalize(x["residual"]), phase.normalize(y["residual"])
            groups = [name for name, _ in qlabels]
            methods = scores(q, a, groups, SEED, check=phase.reference(q, a))
            rows.append(dict(comparison=comparison, alternate=alt, packed=packed,
                             queries=len(q), anchors=len(a), methods=methods))
            print(comparison, alt, packed,
                  [[v[m]["rank"] for m in phase.METRICS] for v in methods.values()], flush=True)
    obj = dict(index_sha256=digest, seed=SEED, draws=phase.DRAWS,
               interpretation="Descriptive sensitivity. Unpacked within-album check is post-hoc.",
               results=rows)
    DEST.write_text(json.dumps(obj, allow_nan=False, indent=2)+"\n", encoding="utf-8")


def synthetic():
    """Use the phase stress check's exact AR inputs but independent rotations."""
    def evaluate(q, a, i):
        return scores(q, a, np.zeros(len(q)), [SEED, i])

    phase.stress(SYNTHETIC, METHODS, dict(seed=SEED, input_seed=phase.SEED), evaluate)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--synthetic", action="store_true", help="Run AR stress check only")
    args = parser.parse_args()
    phase.OUT.mkdir(exist_ok=True, parents=True)
    if args.synthetic:
        synthetic()
    else:
        run()
