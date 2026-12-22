"""Do thresholds survive a longer search and a new acoustic channel?

At repo root after vocal_phrase_bench.py develop --render, run in order:
    python -B scripts/vocal_passage.py develop --render
    python -B scripts/vocal_passage.py final --render
Windows offline WinRT voices are needed for initial synthesis only. Omit
--render to reuse the private fixtures. No recordings are uploaded or played.

Hard negatives are counterfactual edits to the input text of each complete
render, never waveform splices. Alarm rates are conditional on these synthetic
passages, not estimates of errors per field hour. The probes use different
takes and texts but the same engine and voices in development and holdout.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import wave

import numpy as np

import vocal_phrase_bench as bench
from vocal_phrase_bench import vp

OUT = bench.BASE/"passage"
BENCH_LOCK = "adee6f6f1295774a1bec0ebe328f41c8e85c3ac1f91561ddcbeb5111c5d912fa"
SEED = 721390
FAMILIES = {
    "develop": (
        "deep pool sheep tool", "warm sand storm hand", "clear lake near cake",
        "fine stone mine phone", "white chair bite bear", "sharp hill carp mill",
        "bold wing fold ring", "brown fox crown box",
    ),
    "final": (
        "good book wood cook", "cheap wine steep sign", "dry grass fry glass",
        "low wall row fall", "round shell sound bell", "short walk port chalk",
        "nice beach rice peach", "main hall plain call", "fresh bread mesh thread",
        "safe camp chafe lamp", "wild west mild best", "loose chain goose pain",
        "fast wheel past seal", "proud king loud thing", "full sail pull nail",
        "kind face mind place",
    ),
}
ANCHORS = (
    "Please make a note of {} near the top of this form.",
    "All the other teams entered {} as their final response.",
    "We last heard the code {} during yesterday's exercise.",
)
LEADS = (
    "The librarian wanted the new assistant to repeat",
    "One of the older students proposed the phrase",
    "Before leaving, my supervisor read the words",
    "Two hours later the instructor finally mentioned",
    "I was almost certain that somebody had written",
    "The youngest member of the group copied",
    "An actor in a rehearsal kept repeating",
    "A little after lunch we decided to use",
    "The volunteer slowly and carefully typed",
    "Nobody at the meeting had ever suggested",
    "We agreed that the official answer should be",
    "For the third attempt the organizer picked",
)
ENDINGS = (
    "without looking at the instructions again.",
    "during the last part of the demonstration.",
    "for a reason that remains a mystery to me.",
    "before the next person could say anything.",
    "in the presence of all the invited guests.",
    "instead of the example on the previous page.",
    "at exactly the right moment in the discussion.",
    "as though the decision had already been made.",
)
BEFORE = (
    "It had been a very busy morning for everyone who came along to help with the exercise.",
    "A few people were still trying to find their seats when the demonstration was about to begin.",
    "Several members of the committee had asked for another chance to see the examples in person.",
    "By the end of the morning our group was beginning to understand how the exercise worked.",
    "The person responsible for arranging the event had taken great care to explain the details.",
    "We arrived at the building just in time to see the first few examples being presented.",
)
AFTER = (
    "There was a short discussion about what had happened before the group continued to the next exercise.",
    "The other people in the room did their best to remember everything that had happened that morning.",
    "Most of the students had their own ideas about how the exercise might be improved in the future.",
    "It took a few minutes for the organizers to collect all the remaining papers from the audience.",
    "Everyone who had taken part was invited to return the following week for a completely different exercise.",
    "The instructor asked whether anybody wanted to take a short break before the final example was presented.",
)
METHODS = ("adjusted_broad_rank_contrast", "spectrum")
FAMILIAR = ("clean", "room_pink6")
SHIFTED = "filtered_strong_room6"
TICK = vp.STEP*vp.FRAME
WIDTH = vp.WIDTH*vp.FRAME
LONG = 4*bench.LENGTH
SIZES = (1, 3, 7)
RATES = (.01, .05, .10, .20)


def jobs(stage):
    """Four unique passages per family, two per voice. Complete matched renders."""
    offset = 0 if stage == "develop" else 4*len(FAMILIES["develop"])
    order = np.random.default_rng(SEED).permutation(len(LEADS)*len(ENDINGS))
    n = len(FAMILIES[stage])*4
    rng = np.random.default_rng(SEED+offset+1)
    centers = rng.permutation(np.arange(n) % 7)
    rates = (.95, 1.05, 1.05, .95)
    for i, terms in enumerate(FAMILIES[stage]):
        a,b,c,d = terms.split()
        phrases = (a+" "+b,b+" "+a,c+" "+b,a+" "+d,c+" "+d)
        for j in range(-3, 4):
            if j < 0:
                pattern = "Begin now. "+ANCHORS[j+3]+" This is the end of the example."
                voice, rate, tick = bench.VOICE["anchor"], (.97,1.,1.03)[j+3], 4
            else:
                number = 4*i+j
                lead, ending = divmod(int(order[offset+number]), len(ENDINGS))
                pattern = ("Thank you for coming to the event today. "+rng.choice(BEFORE)+" "
                           +LEADS[lead]+" {} "+ENDINGS[ending]+" "+rng.choice(AFTER)
                           +" This is the conclusion of the account.")
                voice = bench.VOICE["develop" if j%2 == 0 else "final"]
                rate = rates[j]
                tick = int(8*centers[number]+3+(i+j)%4)
            pos = pattern.index("{}")
            for k, phrase in enumerate(phrases[:1] if j < 0 else phrases):
                yield dict(id=f"{i}-{j+3}-{k}", family=i, context=j, variant=k, voice=voice,
                           rate=rate, tick=tick, text=pattern.format(phrase), start=pos,
                           second=pos+phrase.index(" ")+1, after=pos+len(phrase)+1)


def render(folder, stage):
    design = list(jobs(stage))
    with TemporaryDirectory(dir=folder) as tmp:
        root = Path(tmp)
        (root/"design.json").write_text(json.dumps(design), encoding="utf8")
        metadata = subprocess.check_output(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", bench.SYNTH],
            env=dict(os.environ, PHRASE_BENCH=str(root.resolve())), text=True)
        times = {s.split()[0]: list(map(int, s.split()[1:])) for s in metadata.splitlines()}
        references, probes, durations = [], [], []
        for row in design:
            with wave.open(str(root/(row["id"]+".wav"))) as f:
                if (f.getframerate(),f.getnchannels(),f.getsampwidth()) != (vp.SR,1,2):
                    raise ValueError("Expected mono 16 kHz PCM16")
                y = np.frombuffer(f.readframes(f.getnframes()), dtype="<i2")
            a,b,c = times[row["id"]]
            start = a-row["tick"]*TICK
            anchor = row["context"] < 0
            first = start if anchor else start-bench.PREFIX
            end = start+(bench.LENGTH if anchor else LONG)
            if not 0 <= first <= start <= a < b < c <= end <= len(y):
                raise ValueError(f"Insufficient context for {row['id']}: {first,a,b,c,end,len(y)}")
            (references if anchor else probes).append(y[first:end])
            durations.append(c-a)
    np.savez_compressed(folder/"render.npz", refs=np.stack(references), probes=np.stack(probes),
                        durations=np.array(durations), design=json.dumps(design, sort_keys=True))


def session(folder, stage):
    design = list(jobs(stage))
    n = len(FAMILIES[stage])
    with np.load(folder/"render.npz", allow_pickle=False) as f:
        if json.loads(str(f["design"])) != design:
            raise ValueError("Unexpected fixture design")
        refs, probes, spans = f["refs"], f["probes"], f["durations"]
    if (refs.shape != (n*3, bench.LENGTH) or probes.shape != (n*20, bench.PREFIX+LONG)
            or refs.dtype != np.dtype("<i2") or probes.dtype != np.dtype("<i2")
            or spans.shape != (len(design),) or np.any(spans <= 0)):
        raise ValueError("Fixture shape or format is inconsistent")
    hashes = [hashlib.sha256(y).hexdigest() for group in (refs, probes) for y in group]
    if len(set(hashes)) != len(hashes):
        raise ValueError("Duplicate PCM")
    positions = np.array([r["tick"] for r in design if r["context"] >= 0 and r["variant"] == 0])
    return (refs.reshape(n,3,-1), probes.reshape(n,4,5,-1), positions,
            dict(pcm_sha256=bench.fingerprint(hashes), utterances=len(hashes),
                 span_seconds=[float(spans.min()/vp.SR), float(spans.max()/vp.SR)],
                 beyond_template=int((spans > WIDTH).sum())))


def waveform(block, condition, seed):
    """Full-passage SNR. Identical room and noise within each five-way context."""
    y = np.asarray(block, float)
    if y.shape != (5, LONG+bench.PREFIX):
        raise ValueError("Expected five complete passages with pre-roll")
    if condition == "clean":
        return bench.normalize(y[:, bench.PREFIX:])
    if condition not in ("room_pink6", SHIFTED):
        raise ValueError("Unknown acoustic condition")
    shifted = condition == SHIFTED
    response = bench.room_response(seed+(50000 if shifted else 0), severe=shifted)
    size = 1 << (len(response)+y.shape[1]-2).bit_length()
    z = np.fft.irfft(np.fft.rfft(y,size)*np.fft.rfft(response,size),size)[:, :y.shape[1]]
    clean = bench.normalize(z[:, bench.PREFIX:])
    noise = np.random.default_rng(seed+10000).standard_normal(LONG)
    pink = np.fft.irfft(np.fft.rfft(noise)/np.sqrt(np.maximum(70.,np.fft.rfftfreq(LONG,1/vp.SR))))
    mixed = clean+bench.normalize(pink)*10**(-6/20)
    if shifted:
        # Same added trace, stronger reverberation and band-limited receiver.
        # Nominal SNR is specified before the channel, not after filtering.
        t = np.arange(-96,97)
        low, high = 300/vp.SR, 3400/vp.SR
        kernel = (2*high*np.sinc(2*high*t)-2*low*np.sinc(2*low*t))*np.kaiser(len(t),8.)
        mixed = np.stack([np.convolve(row,kernel,mode="same") for row in mixed])
    return bench.normalize(mixed)


def score(y, references, selection):
    """Seven overlapping 1.6 s crops with nine starts each, no location hint."""
    clips = np.stack([y[:, i*WIDTH:i*WIDTH+bench.LENGTH] for i in range(7)], axis=1)
    probes = bench.windows(bench.normalize(clips.reshape(-1,bench.LENGTH)))
    def compare(name):
        q = probes[name].reshape(-1, vp.WIDTH, probes[name].shape[-1])
        cost = vp.distances(q, references[name][:,4])
        return np.median(cost, axis=1).reshape(5,7,9)
    broad = compare("broad_rank")
    ratio = broad/np.maximum(np.median(broad, axis=-1, keepdims=True), 1.e-12)
    prediction = bench.predict(probes["nuisance"], selection["models"][METHODS[0]])
    return {METHODS[0]: ratio-prediction.reshape(5,7,1), METHODS[1]: compare("spectrum")}


def collect(stage, refs, probes, selection):
    conditions = FAMILIAR+((SHIFTED,) if stage == "final" else ())
    all_scores = {m: {c: [] for c in conditions} for m in METHODS}
    copy = []
    for i, (gallery, group) in enumerate(zip(refs, probes)):
        a = gallery.astype(float)/32768.
        references = bench.windows(bench.normalize(a))
        for j, block in enumerate(group):
            x = block.astype(float)/32768.
            copy.append(max(bench.max_corr(ref[4*TICK:4*TICK+WIDTH], y[bench.PREFIX:])
                            for ref in a for y in x))
            seed = SEED+4*i+j+(100000 if stage=="final" else 0)
            for condition in conditions:
                scores = score(waveform(x, condition, seed), references, selection)
                for name, value in scores.items():
                    all_scores[name][condition].append(value)
        if (i+1) % 4 == 0:
            print(stage, i+1, "families processed", flush=True)
    return {m: {c: np.stack(x) for c, x in group.items()}
            for m, group in all_scores.items()}, np.array(copy)


def nested(scans, positions, count):
    """Use exactly 9, 25 or 57 distinct starts, merging shared boundaries.

    Shorter spans are centered on the known target slot when possible.
    This intentionally supplies a localization hint to the limited search.
    The 6.4 s search always uses all crops and gets no such hint.
    """
    if count not in SIZES or scans.shape != (len(positions),5,7,9):
        raise ValueError("Unexpected number of crops or scan shape")
    first = np.clip(positions//8-count//2, 0, 7-count)
    costs = np.full((len(scans),5,8*count+1), np.inf)
    for i in range(count):
        current = scans[np.arange(len(scans)), :, first+i]
        sl = slice(8*i,8*i+9)
        costs[:, :, sl] = np.minimum(costs[:, :, sl], current)
    if not np.isfinite(costs).all():
        raise ValueError("Invalid scan costs")
    return costs, positions-8*first


def cutoff(negative_minima, rate):
    """Empirical sensitivity point, without an independent false-alarm guarantee."""
    x = np.sort(np.asarray(negative_minima, float).ravel())
    if not 0 < rate < 1 or not len(x) or not np.isfinite(x).all():
        raise ValueError("Need finite negative scores and a probability in (0, 1)")
    return float(np.nextafter(x[int(rate*len(x))], -np.inf))


def calibrate(scores, positions, selection):
    thresholds = {}
    for method, probes in scores.items():
        thresholds[method] = {"frozen": selection["selection"][method]["cutoff"]}
        for k, title in zip(SIZES, ("short", "middle", "whole")):
            minima = [nested(probes[c], positions, k)[0][:,1:].min(-1) for c in FAMILIAR]
            for rate in RATES if k == 7 else (.10,):
                thresholds[method][title+str(round(rate*100))] = cutoff(minima, rate)
    return thresholds


def clusters(mask):
    """Merge adjacent accepted starts whose 800 ms intervals touch."""
    n = 0
    for row in mask.reshape(-1, mask.shape[-1]):
        indices = np.flatnonzero(row)
        if len(indices):
            n += 1+int((np.diff(indices) > 8).sum())
    return n


def summarize(costs, positions, threshold):
    n, _, starts = costs.shape
    seconds = (starts-1)*.1+.8
    result = bench.summary(costs.min(-1), threshold)
    accepted = costs <= threshold
    detected = accepted[:,0].any(-1)
    winners = costs.argmin(-1)
    unique = np.isclose(costs, costs.min(-1,keepdims=True), atol=1.e-9, rtol=0.).sum(-1)==1
    valid = unique[:,0] & detected
    errors = winners[:,0]-positions
    located = valid & (np.abs(errors) <= 1)
    bins = 3*positions//starts
    false_bins = 3*winners[:,1:][accepted[:,1:].any(-1) & unique[:,1:]]//starts
    alarms = clusters(accepted[:,1:])
    negative_seconds = 4*n*seconds
    return dict(**result, distinct_starts=starts, seconds=round(seconds, 1),
                negative_seconds=round(negative_seconds, 1),
                localized=int(located.sum()), early=int((valid & (errors < -1)).sum()),
                late=int((valid & (errors > 1)).sum()), tied_positive=int((detected & ~valid).sum()),
                target_thirds=np.bincount(bins,minlength=3).tolist(),
                localized_thirds=np.bincount(bins[located],minlength=3).tolist(),
                false_peak_thirds=np.bincount(false_bins,minlength=3).tolist(),
                false_starts=int(accepted[:,1:].sum()), false_merged=alarms,
                false_merged_per_hour=alarms*3600/negative_seconds)


def describe(scans, positions, thresholds):
    results = {}
    for method, probes in scans.items():
        results[method] = {}
        for condition, values in probes.items():
            panel = {}
            for count in SIZES:
                costs, onset = nested(values, positions, count)
                panel[str(count)] = {name: summarize(costs,onset,cut)
                                     for name, cut in thresholds[method].items()}
            results[method][condition] = panel
    return results


def digest():
    return bench.fingerprint([bench.code_digest(), Path(__file__).read_text(encoding="utf8")])


def save(path, value):
    text = json.dumps(value, indent=2, allow_nan=False)+"\n"
    if path.exists() and text != path.read_text(encoding="utf8"):
        raise ValueError("Refusing to replace a different result: "+path.name)
    path.write_text(text, encoding="utf8")


def analyze(stage, generate=False):
    selection = bench.load_lock(bench.BASE/"develop"/"selection.json", bench.code_digest())
    if selection["selection_sha256"] != BENCH_LOCK:
        raise ValueError("Use the original synthetic benchmark lock")
    lock_path = OUT/"develop"/"lock.json"
    if stage == "final":
        lock = json.loads(lock_path.read_text(encoding="utf8"))
        expected = lock.pop("lock_sha256")
        if lock["source_sha256"] != digest() or expected != bench.fingerprint(lock):
            raise ValueError("Passage calibration or code has changed")
        lock["lock_sha256"] = expected
    folder = OUT/stage
    folder.mkdir(parents=True, exist_ok=True)
    if generate:
        if (folder/"render.npz").exists():
            raise FileExistsError("Keep existing fixtures. Omit --render to reuse them.")
        render(folder, stage)
    refs, probes, positions, metadata = session(folder, stage)
    scores, corr = collect(stage, refs, probes, selection)
    if stage == "develop":
        lock = dict(bench_lock=BENCH_LOCK, source_sha256=digest(),
                    development_pcm=metadata["pcm_sha256"], primary="whole10",
                    thresholds=calibrate(scores,positions,selection))
        lock["lock_sha256"] = bench.fingerprint(lock)
        save(lock_path,lock)
    report = dict(stage=stage, source_sha256=digest(), lock_sha256=lock["lock_sha256"],
                  seed=SEED, contexts=len(positions), roles=bench.ROLES, metadata=metadata,
                  max_template_r=float(corr.max()),
                  copy_flags=np.flatnonzero(corr > bench.COPY_LIMIT).tolist(),
                  thresholds=lock["thresholds"],
                  methods=describe(scores, positions, lock["thresholds"]),
                  limits="Unique texts share carrier fragments and synthetic speakers. All four "
                         "negative versions of a context share material, acoustics and position. "
                         "The short spans receive an oracle location hint. Whole-passage "
                         "alarms per hour refer to dense constructed negatives. No field rates.")
    save(folder/"report.json", report)
    np.savez_compressed(folder/"scans.npz", positions=positions, maximum_r=corr,
                        **{m+"_"+c: v for m, panel in scores.items() for c, v in panel.items()})
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("develop","final"))
    parser.add_argument("--render", action="store_true")
    args = parser.parse_args()
    results = analyze(args.stage, args.render)
    print("Lock", results["lock_sha256"], results["metadata"])
    for method, panel in results["methods"].items():
        for name, data in panel.items():
            for threshold in ("short10", "whole10"):
                summary = data["7"][threshold]
                print(method, name, threshold, "localized", summary["localized"],
                      "false pages", summary["false"], "merged/hour",
                      round(summary["false_merged_per_hour"], 1))
