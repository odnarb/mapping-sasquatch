"""Can a same-reader phrase matcher reject pages missing the target?

Run python -B scripts/vocal_absence.py. Uses unmodified MP3s and reads no
field material. Results are private. Indigenous Storybooks (Jasḵwaan Bedard,
Old Massett Haida, CC BY-NC-SA 3.0) https://indigenousstorybooks.ca/stories/hdn/
https://github.com/global-asp/isb-audio/tree/350149eec8a2ececac2c257618d5b6cb1d55cde8/hdn
Store 0002/mp3/02..16 in data/references/controls/haida/hdn, and files 02..11
for 0004, 0005, 0006 in controls/haida_negatives/hdn/<story> under data/references.
Names are the original two-digit MP3 names. Printed absence is a proxy.
"""
import hashlib
import json

import numpy as np

import vocal_phrase as phrase

NEG = phrase.ROOT / "controls" / "haida_negatives" / "hdn"
DEST = phrase.DEST.with_name("absence.json")
# Frozen before scoring the negative stories. IDs refer to MP3s, not pages.
GALLERY = (2, 3, 5, 8, 9)
CALIBRATE = (10, 11, 13, 14, 16)
LATER = (4, 6, 7, 12, 15)
STORIES = ("0004", "0005", "0006")
METHODS = ("spectrum", "mean_spectrum", "energy")


def threshold(opening_costs):
    x = np.asarray(opening_costs)
    if x.shape != (5,) or not np.isfinite(x).all():
        raise ValueError("Need five finite calibration costs")
    return float(np.sort(x)[3])


def costs(windows, anchors, method):
    if method == "mean_spectrum":
        x = windows["spectrum"].mean(axis=1)
        y = anchors["spectrum"].mean(axis=1)
        return ((x[:, None, :] - y[None, :, :])**2).sum(axis=-1)
    return phrase.distances(windows[method], anchors[method])


def classify(values, cutoff):
    values = np.asarray(values)
    if values.ndim != 1 or not len(values) or not np.isfinite(values).all():
        raise ValueError("Invalid scan")
    best = int(values.argmin())
    hit = bool(values[best] <= cutoff)
    unique = np.isclose(values, values[best], rtol=0, atol=1e-9).sum() == 1
    return dict(opening=bool(values[0] <= cutoff), anywhere=hit,
                later=bool(hit and unique and best*phrase.STEP > phrase.OPEN),
                best_offset_s=round(best*phrase.STEP*phrase.FRAME/phrase.SR, 3) if unique else None,
                opening_cost=float(values[0]), best_cost=float(values[best]))


def max_corr(x, y):
    """Largest absolute normalized correlation of template x anywhere in y."""
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    n = len(x)
    if len(y) < n or n < 2:
        raise ValueError("Bad waveform lengths")
    x = x-x.mean()
    size = 1 << (len(y)+n-2).bit_length()
    conv = np.fft.irfft(np.fft.rfft(y, size)*np.fft.rfft(x[::-1], size), size)
    integrals = np.cumsum(np.r_[0., y])
    sums = integrals[n:]-integrals[:-n]
    powers = np.cumsum(np.r_[0., y*y])
    ss = powers[n:]-powers[:-n] - sums**2/n
    # Prefix-sum differences lose precision on near-silence after loud
    # signals. Ignore patches below -90 dBFS centered RMS. Recompute the
    # winning correlation directly with centered samples before flagging.
    valid = ss > n*1e-9
    xx = x@x
    if not valid.any() or xx <= n*1e-9:
        return 0.
    scores = np.zeros(len(ss))
    scores[valid] = np.abs(conv[n-1:len(y)][valid])/np.sqrt(ss[valid]*xx)
    start = int(np.argmax(scores))
    patch = y[start:start+n]
    patch = patch-patch.mean()
    return min(1., float(abs(x@patch)/np.sqrt(xx*(patch@patch))))


def totals(pages):
    return dict(pages=len(pages), windows=sum(p["windows"] for p in pages),
                searched_s=round(sum(p["searched_s"] for p in pages), 3),
                **{m: {k: sum(p[m][k] for p in pages) for k in ("opening", "anywhere", "later")}
                   for m in METHODS})


def run():
    if sorted(GALLERY+CALIBRATE+LATER) != list(phrase.IDS):
        raise ValueError("Gallery, calibration and test must be disjoint")
    hashes = {}

    def read(key, path):
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest in hashes.values():
            raise ValueError("Repeated file: "+key)
        hashes[key] = digest
        return phrase.decode(path)

    clips = {i: read(f"0002/{i:02d}", phrase.BASE/"hdn"/f"{i:02d}.mp3") for i in phrase.IDS}
    seq = {i: phrase.features(y) for i, y in clips.items()}
    onset = {i: int(data[0][0]) for i, data in seq.items()}

    def gallery(ids):
        return {k: np.stack([seq[i][1][k][0] for i in ids]) for k in ("spectrum", "energy")}

    # Replicate the earlier leave-one-out position experiment with time order
    # erased. This is distinct from the fixed-gallery presence/absence test.
    whole = gallery(phrase.IDS)
    unordered = {i: costs(data[1], whole, "mean_spectrum") for i, data in seq.items()}
    ablation = {k: phrase.evaluate(unordered, onset, phrase.LABELS[k])
                for k in ("hdn_audio", "hdn_print")}

    anchors = gallery(GALLERY)
    reference = {}
    for i in GALLERY+CALIBRATE:
        start = onset[i]*phrase.FRAME
        reference[i] = clips[i][start:start+phrase.WIDTH*phrase.FRAME]
    bounds = {}
    for method in METHODS:
        first = [float(np.median(costs(seq[i][1], anchors, method)[0])) for i in CALIBRATE]
        bounds[method] = dict(costs=first, cutoff=threshold(first))

    def probe(story, i, y):
        starts, windows = phrase.features(y)
        seconds = (starts[-1] - starts[0] + phrase.WIDTH)*phrase.FRAME/phrase.SR
        corr = max(max_corr(x, y) for x in reference.values())
        result = dict(story=story, clip=i, windows=len(starts), searched_s=float(seconds),
                      max_reference_corr=corr, possible_copy=corr > .95)
        for method in METHODS:
            values = np.median(costs(windows, anchors, method), axis=1)
            result[method] = classify(values, bounds[method]["cutoff"])
        return result

    later = [probe("0002", i, clips[i]) for i in LATER]
    negatives = [probe(s, i, read(f"{s}/{i:02d}", NEG/s/f"{i:02d}.mp3"))
                 for s in STORIES for i in range(2, 12)]
    return dict(gallery=GALLERY, calibration=CALIBRATE, bounds=bounds,
                ablation=ablation, later_positives=totals(later),
                transcript_negatives=totals(negatives),
                by_story={s: totals([p for p in negatives if p["story"] == s]) for s in STORIES},
                probes=later+negatives, sha256=hashes,
                limits="Same reader, story confound, no fluent verification or word boundaries. "
                       "Later labels reuse earlier material. Scans overlap. Copy flag uses "
                       "unchanged-speed 800 ms openings against the entire probe.")


if __name__ == "__main__":
    report = run()
    DEST.parent.mkdir(parents=True, exist_ok=True)
    DEST.write_text(json.dumps(report, allow_nan=False, indent=2)+"\n", encoding="utf-8")
    for field in ("later_positives", "transcript_negatives", "by_story"):
        print(field, report[field])
    print("Possible copies:", [(p["story"], p["clip"]) for p in report["probes"] if p["possible_copy"]])
