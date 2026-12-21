"""Scan whole target tracks for short spectral reuse on a 100 ms grid.

Run with OPENBLAS_NUM_THREADS=2 after vocal_queue_audit.py. Includes tracks
as their own references outside the current window. Results below the
exploratory threshold are omitted. Each reference contributes one maximum
per query. These are proposals, never proof of reuse or speaker identity.
"""
import argparse
import json
import time

import numpy as np

from vocal_scan import OUT, SR
from vocal_short_replays import HALF, read_csv, load_audio
from vocal_spectral_reuse import build, screen, recordings, SPEEDS

DEST = OUT/"dense_reuse"
FLOOR = .60
STEP = SR//10


def series(name, y):
    for p in range(HALF, len(y)-HALF+1, STEP):
        x = y[p-HALF:p+HALF]
        # Skip inaudible or constant windows.
        if np.std(x) > 10**(-75/20):
            yield dict(source=name, center=p/SR, check=None, expected=None), x, None


def plan(inventory, selected, remaining):
    """Complete the other undirected pairs and self-comparisons in one direction.

    The original selected targets already serve as queries against every file.
    """
    if remaining:
        rest = sorted((r for r in inventory if r["id"] not in selected),
                      key=lambda r: (float(r["seconds"]), r["id"]))
        return [(r, rest[i:]) for i,r in enumerate(rest)]
    return [(r, inventory) for r in inventory if r["id"] in selected]


def run(only=None, offset=0, alternate=False, remaining=False):
    start = time.monotonic()
    inventory = read_csv(OUT/"inventory.csv")
    targets = json.loads((OUT/"segments/queue_audit.json").read_text())["field"]["tracks"]
    if only and not set(only).issubset({r["id"] for r in inventory}):
        raise ValueError("Unrecognized source")
    if remaining and (only or alternate or offset):
        raise ValueError("Use --remaining alone after the default run")
    sources = plan(inventory, only or targets, remaining)
    DEST.mkdir(parents=True, exist_ok=True)
    for r, refs in sources:
        name = r["id"]
        y = load_audio(r, int(r["selected_channel"]))
        probes = list(series(name, y[offset:]))
        for k,_,_ in probes:
            k["center"] = round(k["center"]+offset/SR, 6)
        if not probes:
            raise ValueError("No usable queries")
        # Cap memory even when a release runs for tens of minutes.
        groups = [probes[i:i+960] for i in range(0, len(probes), 960)]
        small = build(groups[0]) if len(groups) == 1 else None
        prefix = name+f"_{offset}__"
        # Shorter references first for early inspection during long runs.
        refs = sorted(refs, key=lambda s: float(s["seconds"]))
        for ref, kind, sha, signal in recordings(refs, alternate, False):
            rows = []
            for batch in groups:
                keys, bank = small or build(batch)
                rows.extend(screen(signal, keys, bank, ref))
            hits = [x for x in rows if x["r"] >= FLOOR]
            record = dict(query=name, reference=ref, source_sha256=r["sha256"], sha256=sha,
                          alternate=alternate, offset_samples=offset, step_samples=STEP,
                          rates=SPEEDS, threshold=FLOOR, scanned=len(rows), hits=hits)
            target = DEST/(prefix+ref+("_alt" if alternate else "_primary")+".json")
            target.write_text(json.dumps(record, indent=2, allow_nan=False)+"\n")
            print(name, ref, len(rows), len(hits), sum(k["r"] >= .80 for k in hits),
                  round(time.monotonic()-start, 1), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", nargs="+")
    parser.add_argument("--alternate", action="store_true")
    parser.add_argument("--half-step", action="store_true")
    parser.add_argument("--remaining", action="store_true")
    args = parser.parse_args()
    run(args.only, STEP//2 if args.half_step else 0, args.alternate, args.remaining)
