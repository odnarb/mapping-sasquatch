"""Finite-corpus recovery of the marmoset order control at sparse sample sizes.

Run python -B scripts/vocal_marmoset_power.py from the repository root.
Only needs NumPy and the version-checked input of vocal_marmoset.py.
Wewhare, Burkart & Wierucka, doi:10.1016/j.isci.2026.118484, CC BY 4.0.

Each trial subsamples whole bouts and holds out both animals of each test
dyad. Every score uses new training counts. Trials reuse the six available
animals, so their frequency of recovery is conditional on this corpus.
"""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations, product
import json
import math

import numpy as np

import vocal_marmoset as m

DEST = m.DEST.with_name("marmoset_power.json")
SEED = 809316
TRIALS = 1024
DRAWS = 199
ALPHA = .05
MODES = ("runs", "runs_and_ends")
SCENARIOS = ("observed", "uniform", "repeat_only")
DESIGNS = tuple((3, t) for t in (7, 38, 62, 103, 203, 400, 600)) + tuple(
    (9, t) for t in (203, 400, 800, 1600))


def table(word):
    return np.bincount(m.edges(word), minlength=m.BINS)


def generator(rows):
    """Global calibration for synthetic controls ONLY, never for prediction."""
    counts = sum(table(row.word) for row in rows).reshape(m.K, m.K)
    starts = np.bincount([m.ALPHABET.index(r.word[0]) for r in rows], minlength=m.K)
    start = (starts + .5) / (starts.sum() + .5*m.K)
    return start, m.models(counts)[1]


def support(word, fixed, start, repeat):
    """Conditional path law of a chain with only repeat and pooled destination.

    A run order fixes all transition counts, hence its path probability.
    Counts minus arrivals gives the first symbol, even on a closed path.
    Every admissible run order has equal run-length multiplicity. Keeping
    endpoints fixes departure and arrival totals. Then all admissible paths
    have equal probability under this repeat-only chain.
    """
    choices = m.run_choices(word, fixed)
    tables = np.array([np.bincount(x, minlength=m.BINS) for x in choices])
    totals = np.array([word.count(c) for c in m.ALPHABET])
    arrivals = tables.reshape(-1, m.K, m.K).sum(1)
    first = totals - arrivals
    logp = first @ np.log(start) + tables @ np.log(repeat.ravel())
    if fixed and np.ptp(logp) > 1e-9:
        raise ArithmeticError("Endpoint conditioning failed to remove repeat-only bias")
    p = np.exp(logp - logp.max())
    return tables, p / p.sum()


class Corpus:
    """Index each unique source once, retaining the real recording structure."""

    def __init__(self, rows):
        if not rows or len({r.source for r in rows}) != len(rows):
            raise ValueError("Expected unique filenames")
        self.rows = rows
        self.lengths = np.array([len(r.word)-1 for r in rows])
        self.tables = np.array([table(r.word) for r in rows])
        self.pairs = sorted({r.dyad for r in rows})
        self.pair = np.array([self.pairs.index(r.dyad) for r in rows])
        keys = {k: i for i, k in enumerate(sorted({r.recording for r in rows}))}
        self.recording = np.array([keys[r.recording] for r in rows])
        groups = defaultdict(lambda: defaultdict(list))
        for i, (pair, rec) in enumerate(zip(self.pair, self.recording)):
            groups[pair][rec].append(i)
        self.groups = [[np.array(ix) for ix in groups[j].values()]
                       for j in range(len(self.pairs))]
        self.matchings = [p for p in combinations(range(len(self.pairs)), 3)
                          if len({a for j in p for a in self.pairs[j]}) == 6]
        self.start, self.repeat = generator(rows)

    def sample(self, n_pairs, target, rng):
        """Random dyads, random recordings, then whole random bouts at the boundary.

        Assign equal transition budgets (remainder at random). Keep the nearest
        attainable prefix per pair, always taking at least one intact bout.
        """
        if n_pairs == 3 and self.matchings:
            chosen = self.matchings[rng.integers(len(self.matchings))]
        elif n_pairs == len(self.pairs):
            chosen = range(n_pairs)
        else:
            raise ValueError("Expected three disjoint dyads or the complete design")
        if target < n_pairs:
            raise ValueError("Need a positive budget in each dyad")
        base, extra = divmod(target, n_pairs)
        selected = []
        for j, pair in enumerate(rng.permutation(chosen)):
            want = base + (j < extra)
            for rec in rng.permutation(len(self.groups[pair])):
                ix = self.groups[pair][rec]
                size = int(self.lengths[ix].sum())
                if size < want:
                    selected.extend(ix)
                    want -= size
                    continue
                order = rng.permutation(ix)
                errors = np.abs(np.cumsum(self.lengths[order])-want)
                take = int(errors.argmin())+1
                if size > want and selected and self.pair[selected[-1]] == pair and want <= errors.min():
                    take = 0
                selected.extend(order[:take])
                break
            else:
                raise ValueError("A dyad is too small for this budget")
        return np.array(selected, dtype=int)


class Alternatives:
    """Pre-index all admissible run orders, including their multiplicities."""

    def __init__(self, corpus, mode):
        if mode not in MODES:
            raise ValueError("Unknown conditioning")
        law = {}
        sizes, offsets, options, cdfs = [], [], [], []
        for row in corpus.rows:
            if row.word not in law:
                law[row.word] = support(row.word, mode == MODES[1], corpus.start, corpus.repeat)
            tables, p = law[row.word]
            offsets.append(len(options))
            sizes.append(len(p))
            cdfs.append(np.cumsum(p)[:-1])
            options.extend(tables)
        self.options = np.array(options, dtype=np.int16)
        self.sizes = np.array(sizes)
        self.offsets = np.array(offsets)
        self.cdfs = cdfs
        self.movable = np.array([bool(np.any(x != x[0])) for x, _ in
                                 (law[r.word] for r in corpus.rows)])

    def indices(self, ix, rng, draws):
        """Rows 0 and 1 are matched controls, then a shared permutation bank."""
        sizes = self.sizes[ix]
        unif = rng.integers(sizes)
        repeat = [np.searchsorted(self.cdfs[i], u) for i, u in zip(ix, rng.random(len(ix)))]
        exact = math.prod(map(int, sizes)) <= draws
        if exact:
            bank = np.array(list(product(*(range(s) for s in sizes))), dtype=int)
        else:
            bank = rng.integers(sizes, size=(draws, len(ix)))
        return self.offsets[ix] + np.vstack([unif, repeat, bank]), exact


class Design:
    """Each dyad is scored once, every recording equally within that dyad."""

    def __init__(self, corpus, ix):
        self.ix = ix
        used, local = np.unique(corpus.pair[ix], return_inverse=True)
        pairs = [corpus.pairs[j] for j in used]
        self.disjoint = np.array([[set(a).isdisjoint(b) for b in pairs] for a in pairs], float)
        if not self.disjoint.any(axis=1).all():
            raise ValueError("No disjoint dyad available for training")
        records, rid = np.unique(corpus.recording[ix], return_inverse=True)
        self.records = len(records)
        self.transitions = int(corpus.lengths[ix].sum())
        self.minimum_test = int(np.bincount(local, weights=corpus.lengths[ix]).min())
        totals = np.bincount(rid, weights=corpus.lengths[ix])
        nrec = np.array([len(np.unique(rid[local == j])) for j in range(len(used))])
        self.weights = 1 / (totals[rid] * nrec[local])
        self.local = local
        self.raw = corpus.tables[ix]
        self.fold = np.arange(len(pairs))[:, None] == local
        self.train = self.fold @ self.raw
        self.test = (self.fold*self.weights) @ self.raw

    def score(self, train, test):
        """Log score ratio for switches. Identical self probabilities cancel."""
        shape = (*train.shape[:-1], m.K, m.K)
        counts = (self.disjoint @ train).reshape(shape)
        off = 1 - np.eye(m.K)
        switches = counts * off
        pooled = (switches.sum(-2, keepdims=True) + .5) * off
        pooled /= pooled.sum(-1, keepdims=True)
        full = (switches + 4*pooled)/(switches.sum(-1, keepdims=True) + 4)
        ratio = (full + np.eye(m.K))/(pooled + np.eye(m.K))
        return (test.reshape(shape) * np.log2(ratio)).sum((-1,-2)).mean(-1)

    def trial(self, law, rng, draws):
        changing = law.movable[self.ix]
        ix = self.ix[changing]
        truth = float(self.score(self.train, self.test))
        if not len(ix):
            return 0, [truth]*3, [1.]*3, True
        indices, exact = law.indices(ix, rng, draws)
        # Only rows able to change a table need to be resampled and refitted.
        delta = law.options[indices] - self.raw[changing].astype(np.int16)
        fold = self.fold[:, changing].astype(float)
        train = self.train + fold @ delta
        test = self.test + (fold*self.weights[changing]) @ delta
        scores = self.score(train, test)
        gains = np.r_[truth, scores[:2]]
        tail = np.sum(scores[2:, None] >= gains - 1e-10, axis=0)
        extra = 0 if exact else 1
        p = (tail+extra)/(len(scores)-2+extra)
        return len(ix), gains, p, exact


def summary(values):
    return [float(x) for x in np.percentile(values, (10, 50, 90))]


def analyze(corpus, laws, n_pairs, target, trials=TRIALS, draws=DRAWS, seed=SEED):
    if trials < 1 or draws < 1:
        raise ValueError("Trials and draws must be positive")
    rngs = [np.random.default_rng([seed, n_pairs, target, j]) for j in range(3)]
    counts = defaultdict(list)
    tests = defaultdict(list)
    for _ in range(trials):
        ix = corpus.sample(n_pairs, target, rngs[0])
        design = Design(corpus, ix)
        for key, value in (("transitions", design.transitions), ("bouts", len(ix)),
                           ("recordings", design.records), ("minimum_test", design.minimum_test)):
            counts[key].append(value)
        for j, mode in enumerate(MODES):
            tests[mode].append(design.trial(laws[mode], rngs[j+1], draws))
    report = {"dyads": n_pairs, "target": target,
              "quantiles": {k: summary(x) for k, x in counts.items()}}
    for mode, rows in tests.items():
        movable, scores, p, exact = (np.asarray(x) for x in zip(*rows))
        record = {"exact": int(exact.sum()), "movable": summary(movable),
                  "no_movable": int((movable==0).sum())}
        for j, scenario in enumerate(SCENARIOS):
            positive = scores[:, j] > 1e-10
            record[scenario] = {
                "gain_quantiles": summary(scores[:, j]),
                "positive": int(positive.sum()),
                "tail05": int((p[:, j] <= ALPHA).sum()),
                "positive05": int((positive & (p[:, j] <= ALPHA)).sum()),
                "positive025": int((positive & (p[:, j] <= ALPHA/len(MODES))).sum()),
            }
        report[mode] = record
    return report


def run(trials=TRIALS, draws=DRAWS):
    if sha256(m.SOURCE.read_bytes()).hexdigest() != m.SHA:
        raise ValueError("Unexpected input version")
    c = Corpus(m.load(m.SOURCE))
    laws = {mode: Alternatives(c, mode) for mode in MODES}
    report = {
        "sha256": m.SHA, "seed": SEED, "trials": trials, "draws": draws,
        "animals": len({a for pair in c.pairs for a in pair}),
        "alphabet": m.ALPHABET,
        "token_counts": dict(Counter("".join(r.word for r in c.rows))),
        "transition_counts": c.tables.sum(0).reshape(m.K, m.K).tolist(),
        "repeat_null_initial": c.start.tolist(), "repeat_null_model": c.repeat.tolist(),
        "interpretation": [
            "Finite-corpus resampling without replacement inside each trial. Quantiles p10/p50/p90.",
            "The same six animals supply all designs. Dyads can share animals in the nine-pair design.",
            "Random complete recordings plus nearest whole-bout prefix at the boundary per dyad.",
            "No edges between bouts. Held-out pair absent in both roles from training. Each pair and",
            "each recording within a pair weighted equally. Gain in bits per transition vs repeat model.",
            "Each test conditions on per-bout counts and self transitions. Second test fixes endpoints.",
            "Uniform controls randomize compatible run order. Synthetic repeat-only controls sample",
            "the same compatible orders according to a pooled chain fit on the complete corpus for",
            "generation only. With fixed endpoints the two control distributions coincide.",
            "Refit every surrogate. Upper tails include ties. Exact enumeration up to draw budget,",
            "otherwise plus-one Monte Carlo. Positive025 requires positive gain and p <= .05/2.",
            "Sizes are design diagnostics. No inference across targets, detectors or populations.",
        ],
        "designs": [],
    }
    for n_pairs, target in DESIGNS:
        row = analyze(c, laws, n_pairs, target, trials, draws)
        report["designs"].append(row)
        for mode in MODES:
            print(n_pairs, target, mode, "n", row["quantiles"]["transitions"],
                  "movable", row[mode]["movable"], "positive025",
                  [row[mode][s]["positive025"] for s in SCENARIOS], flush=True)
    DEST.parent.mkdir(parents=True, exist_ok=True)
    DEST.write_text(json.dumps(report, indent=2, allow_nan=False)+"\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=TRIALS)
    parser.add_argument("--draws", type=int, default=DRAWS)
    args = parser.parse_args()
    run(args.trials, args.draws)
