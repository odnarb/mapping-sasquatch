"""Diagnose the strict within-album packing sensitivity, using fixed phases.

Run after vocal_phase_null.py. No new phases, metrics or temporal scales.
All, earliest finish and latest start are crossed on the two sides. The
two greedy packings have maximal count, not necessarily the same centers.
A template is re-estimated when its query pool changes. This is a paired
descriptive follow-up selected after viewing the original ranks.
"""
import json

import numpy as np

import vocal_phase_null as phase
from vocal_reuse_index import disjoint, union

DEST = phase.OUT/"packing_phase.json"


def selections(centers):
    """Select nonoverlapping windows in each direction, ordered chronologically."""
    index = {t: i for i, t in enumerate(centers)}
    if not centers or len(index) != len(centers):
        raise ValueError("Need nonempty unique centers")

    def pack(sign):
        rows = [dict(start_s=sign*t-.4, end_s=sign*t+.4, center_s=t) for t in centers]
        return np.array([index[t] for t in sorted(disjoint(rows))])

    return dict(all=np.arange(len(centers)), early=pack(1), late=pack(-1))


def coverage(centers, which):
    support = union([(centers[i]-.4, centers[i]+.4) for i in which])
    seconds = sum(end-start for start, end in support)
    return dict(count=len(which), seconds=round(seconds, 6),
                redundancy=round(1-seconds/(.8*len(which)), 10))


def crossed(q, a, qsets, asets, z, method):
    """Reuse each full anchor matrix to evaluate three anchor weightings."""
    if method not in phase.METHODS:
        raise ValueError("Unexpected phase variant")
    stats = {}
    for label, qi in qsets.items():
        if method == "phase" and label != "all":
            continue  # Common rotation commutes with selecting query rows.
        x = q[qi]
        fixed = 0. if method == "phase" else x.mean(0, keepdims=True)
        keep = qsets if method == "phase" else {label: np.arange(len(x))}
        for batch in phase.rotations(x, z, fixed):
            d = phase.costs(batch, a)
            for left, rows in keep.items():
                for right, cols in asets.items():
                    values = phase.statistics(d[:, rows[:, None], cols])
                    stats.setdefault((left, right), []).append(values)
    return {key: {name: phase.summarize(metric)
                  for name, metric in zip(phase.METRICS, np.concatenate(parts, axis=1))}
            for key, parts in stats.items()}


def diagnose(q, a, qc, ac, z):
    qsets, asets = selections(qc), selections(ac)
    cpu = phase.reference(q, a)
    summary = {k: crossed(q, a, qsets, asets, z, k) for k in phase.METHODS}
    results = []
    for left, qi in qsets.items():
        for right, aj in asets.items():
            d = cpu[np.ix_(qi, aj)]
            winners, counts = np.unique(d.argmin(0), return_counts=True)
            removed = ~np.isin(cpu[:, aj].argmin(0), qi)
            methods = {k: summary[k][left, right] for k in phase.METHODS}
            for value in methods.values():
                actual = [value[m]["actual"] for m in phase.METRICS]
                np.testing.assert_allclose(actual, [d.min(), np.median(d.min(0))], atol=1e-10, rtol=0)
            results.append(dict(query=left, anchor=right, queries=len(qi), anchors=len(aj),
                                distinct_nearest_queries=len(winners), most_anchors_per_query=int(counts.max()),
                                nearest_query_removed=int(removed.sum()),
                                methods=methods))
    pool = []
    for centers, sets in ((qc, qsets), (ac, asets)):
        pool.append(dict(coverage={k: coverage(centers, s) for k, s in sets.items()},
                         common_packed=len(np.intersect1d(sets["early"], sets["late"]))))
    return dict(queries=pool[0], anchors=pool[1], grid=results)


def compare(previous, results, alt):
    """Verify both endpoints against the frozen packed and unpacked run."""
    rows = [r for r in previous["results"] if r["alternate"] == alt and r["comparison"] == "within"]
    if len(rows) != 2 or {r["packed"] for r in rows} != {False, True}:
        raise ValueError("Expected both baseline packings")
    for row in rows:
        case = "early" if row["packed"] else "all"
        check, = [r for r in results["grid"] if r["query"] == r["anchor"] == case]
        for key in phase.METHODS:
            for m in phase.METRICS:
                expected = row["methods"][key][m]
                got = check["methods"][key][m]
                for k, v in expected.items():
                    np.testing.assert_allclose(got[k], v, atol=1e-10, rtol=0)


def run():
    index, digest = phase.source()
    previous = json.loads(phase.DEST.read_text())
    if (previous["index_sha256"], previous["seed"], previous["draws"]) != (digest, phase.SEED, phase.DRAWS):
        raise ValueError("Stale phase study")
    z = phase.factors(phase.SEED)
    rows = []
    for alt, audio, _ in phase.channels(index):
        def prepare(name):
            labels, x = phase.locations(audio, index["tracks"], [name], "strict", False)
            return phase.normalize(x["residual"]), [t for _, t in labels]
        q, qc = prepare(phase.A)
        a, ac = prepare(phase.B)
        result = diagnose(q, a, qc, ac, z)
        compare(previous, result, alt)
        rows.append(dict(alternate=alt, **result))
        for row in result["grid"]:
            print(alt, row["query"], row["anchor"],
                  [r["median_nearest"]["rank"] for r in row["methods"].values()], flush=True)
    obj = dict(index_sha256=digest, seed=phase.SEED, draws=phase.DRAWS,
               interpretation="Post-hoc sensitivity. Rankings are descriptive only.", results=rows)
    DEST.write_text(json.dumps(obj, indent=2, allow_nan=False)+"\n", encoding="utf-8")


if __name__ == "__main__":
    run()
