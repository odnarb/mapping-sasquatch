"""Post-selection check for the field matches in patterns.json.

Regress each frequency band's 12-bin pattern on the corresponding energy
contour. Compare the original winner against every residual pair on the
same mask. This can remove genuine vocal information too. No p-values.
"""
import csv
import hashlib
import json

import numpy as np

from vocal_patterns import descriptors, screen, SIZE
from vocal_scan import ROOT, OUT, SR, decode


def unit(x, axis):
    return x / np.maximum(1e-12, np.linalg.norm(x, axis=axis, keepdims=True))


def remove_level(x, db):
    level = unit(db - db.mean(axis=1, keepdims=True), 1)
    projection = level[:, :, None] * (level[:, :, None] * x).sum(axis=1, keepdims=True)
    residual = x - projection
    frac = (projection**2).sum(axis=(1, 2)) / np.maximum(1e-12, (x**2).sum(axis=(1, 2)))
    return level, unit(residual, (1, 2)), frac


def load(row, exclusions):
    path = ROOT / row["path"]
    if not path.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError("Source outside the local reference folder")
    if hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
        raise ValueError("Audio changed. Re-run the source analysis.")
    y = decode(path, row["selected_channel"])
    times, x = screen(descriptors(y), exclusions)
    width = SR//10
    frames = y[:len(y)//width*width].reshape(-1, width)
    db = 10*np.log10(np.mean(frames**2, axis=1) + 1e-12)
    levels = np.lib.stride_tricks.sliding_window_view(db, SIZE)[np.rint(times*10).astype(int)]
    return times, x, *remove_level(x, levels)


def check(a, b, expected):
    ta, xa, ea, ra, fa = a
    tb, xb, eb, rb, fb = b
    if expected["windows"] != [len(ta), len(tb)]:
        raise ValueError("Different search set. Re-run the source analysis.")
    original = xa.reshape(len(ta), -1) @ xb.reshape(len(tb), -1).T
    i, j = np.unravel_index(original.argmax(), original.shape)
    best = expected["review"][0]
    if ([ta[i], tb[j]] != [best["a_s"], best["b_s"]]
            or abs(original[i, j] - best["cosine"]) > 1e-5):
        raise ValueError("Source selection does not reproduce")
    scores = ra.reshape(len(ra), -1) @ rb.reshape(len(rb), -1).T
    return dict(pairs=int(scores.size), time_s=[float(ta[i]), float(tb[j])],
                original=float(original[i, j]), level_correlation=float(ea[i] @ eb[j]),
                removed_fraction=[float(fa[i]), float(fb[j])], residual=float(scores[i, j]),
                residual_rank=1+int((scores > scores[i, j]).sum()))


def main():
    with (OUT/"inventory.csv").open(encoding="utf8") as f:
        rows = {r["id"]: r for r in csv.DictReader(f)}
    with (OUT/"overlap.csv").open(encoding="utf8") as f:
        spans = list(csv.DictReader(f))
    original = json.loads((OUT/"patterns.json").read_text(encoding="utf8"))
    ids = {"05":"v2_05_mp3", "09":"v2_09_mp3"}
    fields = [k for k,r in rows.items() if r["role"] == "field"]
    ids.update({k:k for k in fields})
    data = {}
    for code, uid in ids.items():
        path = (ROOT/rows[uid]["path"]).as_posix()
        excluded = [(float(r[k+"_start_s"]), float(r[k+"_end_s"])) for r in spans
                    for k in ("a", "b") if r["file_"+k] == path]
        data[code] = load(rows[uid], excluded)
    report = {}
    for i,j in [("05","09")] + [(s,f) for s in ("05","09") for f in fields]:
        key = f"{i}_vs_{j}_exclude_detected_reuse"
        entry = original[key]
        report[key] = check(data[i], data[j], entry) if "review" in entry else entry
    out = OUT/"controls"/"sensitivity.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
