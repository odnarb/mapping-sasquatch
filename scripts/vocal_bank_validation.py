"""Validate a bounded correction and bank-wide calibration on new synthetic text.

Use after vocal_passage_bank.py, at repo root in this order:
    python -B scripts/vocal_bank_validation.py calibrate
    python -B scripts/vocal_bank_validation.py test --render
Omit --render to reuse private offline WinRT fixtures. No playback or uploads.

Calibration treats each earlier passage's 15 absent templates jointly.
The new test bank contains 15 new phrases. Each of 60 fresh contexts has a
matched positive and an all-absent variant. Recordings share voices, wording
fragments and a synthesizer. Report passage counts, never independent people.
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

import vocal_passage_bank as bank
from vocal_passage_bank import p, bench, vp

OUT = bench.BASE/"bank_validation"
SEED = 853826
FAMILIES = (
    "big boat pig coat", "gray mouse play house", "wet sock net rock",
    "lost dog cost fog", "pink dress sink mess", "sweet pear sheet hair",
    "cool drink school blink", "lone dove bone glove", "thick ice stick mice",
    "ripe fruit pipe suit", "rough path tough bath", "wise man size fan",
    "great judge late fudge", "hot sun pot run", "brave boy cave toy",
)
GALLERY = (
    "The answer to the question was {} according to the notes.",
    "Their original version used {} until recently.",
    "I still remember reading {} on that last visit.",
)
LEADS = (
    "My older cousin noticed the words",
    "The owner of the store pointed to the phrase",
    "A visitor from across the river said",
    "Somebody behind the counter called out",
    "The manager asked me to write",
    "Our driver said that he remembered seeing",
    "The voice on the radio announced",
    "Everyone in the queue heard",
    "In the end our neighbors chose",
    "The ticket collector quietly read",
)
ENDINGS = (
    "in the course of the interview.",
    "before turning to the next customer.",
    "as soon as the music stopped.",
    "for the benefit of the children.",
    "at the request of the reporter.",
    "in connection with the local festival.",
)
BEFORE = (
    "There was plenty to see in the market by the river on the morning of the annual festival.",
    "The last passengers were making their way along the platform as the afternoon service was arriving.",
    "Visitors from several parts of the country had been arriving since the middle of the previous week.",
    "At the end of the summer we were invited to spend a few weeks exploring this part of the country.",
    "As soon as the weather improved the visitors began to gather near the entrance to the station.",
)
AFTER = (
    "A small group of musicians was preparing to perform a selection of traditional songs for the visitors.",
    "The crowd moved on toward the center of the market where the local newspaper had arranged an exhibition.",
    "Most of the families had made plans to stay for another evening before returning to their usual routine.",
    "We spent another hour walking around the area and looking for a restaurant with a view of the river.",
    "The last service of the evening left the platform a few minutes after the advertised departure time.",
)
BASE = p.METHODS[0]
CLIPPED = "bounded"
METHODS = (BASE,CLIPPED,"broad_raw","broad_contrast","spectrum")
CONDITIONS = (*p.FAMILIAR,p.SHIFTED,"pink20")


def jobs():
    rng = np.random.default_rng(SEED)
    ordering = rng.permutation(len(LEADS)*len(ENDINGS))
    centers = rng.permutation(np.arange(len(ordering))%7)
    for i,line in enumerate(FAMILIES):
        a,b,c,d = line.split()
        for j in range(-3,4):
            if j < 0:
                pattern = "Here is a short example. "+GALLERY[j+3]+" That ends the example."
                voice,rate,tick = bench.VOICE["anchor"],(.97,1.,1.03)[j+3],4
            else:
                lead,end = divmod(int(ordering[i*4+j]),len(ENDINGS))
                pattern = ("I will tell you what I remember. "+rng.choice(BEFORE)+" "+LEADS[lead]
                           +" {} "+ENDINGS[end]+" "+rng.choice(AFTER)+" That is what happened.")
                voice = bench.VOICE["develop" if j%2==0 else "final"]
                rate = (.95,1.05,1.05,.95)[j]
                tick = 8*int(centers[i*4+j])+3+(i+j)%4
            pos = pattern.index("{}")
            variants = (a+" "+b,) if j < 0 else (a+" "+b,c+" "+d)
            for k,phrase in enumerate(variants):
                yield dict(id=f"{i}-{3+j}-{k}", family=i, context=j, variant=k,
                           text=pattern.format(phrase), voice=voice, rate=rate, tick=tick,
                           start=pos, second=pos+phrase.index(" ")+1, after=pos+len(phrase)+1)


def render():
    design = list(jobs())
    with TemporaryDirectory(dir=OUT) as tmp:
        root = Path(tmp)
        (root/"design.json").write_text(json.dumps(design),encoding="utf8")
        stream = subprocess.check_output(
            ["powershell.exe","-NoProfile","-NonInteractive","-Command",bench.SYNTH],
            env=dict(os.environ,PHRASE_BENCH=str(root.resolve())),text=True)
        times = {s.split()[0]:list(map(int,s.split()[1:])) for s in stream.splitlines()}
        refs,probes,spans = [],[],[]
        for r in design:
            with wave.open(str(root/(r["id"]+".wav"))) as f:
                if (f.getframerate(),f.getnchannels(),f.getsampwidth()) != (vp.SR,1,2):
                    raise ValueError("Need mono 16 kHz PCM16")
                y = np.frombuffer(f.readframes(f.getnframes()),dtype="<i2")
            a,b,c = times[r["id"]]
            start = a-r["tick"]*p.TICK
            anchor = r["context"] < 0
            first = start if anchor else start-bench.PREFIX
            end = start+(bench.LENGTH if anchor else p.LONG)
            if not 0 <= first <= start <= a < b < c <= end <= len(y):
                raise ValueError(f"Invalid synthesis timing for {r['id']}")
            (refs if anchor else probes).append(y[first:end])
            spans.append(c-a)
    np.savez_compressed(OUT/"render.npz",refs=np.stack(refs),probes=np.stack(probes),
                        spans=np.array(spans),design=json.dumps(design,sort_keys=True))


def session():
    design = list(jobs())
    with np.load(OUT/"render.npz",allow_pickle=False) as f:
        if json.loads(str(f["design"])) != design:
            raise ValueError("Fixture design mismatch")
        refs,probes,spans = f["refs"],f["probes"],f["spans"]
    if (refs.shape != (45,bench.LENGTH) or probes.shape != (120,p.LONG+bench.PREFIX)
            or refs.dtype != np.dtype("<i2") or probes.dtype != np.dtype("<i2")
            or len(spans) != len(design) or (spans <= 0).any()):
        raise ValueError("Unexpected fixtures")
    hashes = [hashlib.sha256(y).hexdigest() for x in (refs,probes) for y in x]
    if len(hashes) != len(set(hashes)):
        raise ValueError("Duplicate PCM")
    return refs,probes.reshape(60,2,-1),dict(pcm_sha256=bench.fingerprint(hashes),
                                             beyond_template=int((spans>p.WIDTH).sum()),
                                             max_span_seconds=float(spans.max()/vp.SR))


def corrected(data, bounds):
    raw = {m:data[m] for m in METHODS if m != CLIPPED}
    raw[CLIPPED] = data["broad_contrast"]-np.clip(data["predicted"],*bounds)[...,None,:,None]
    return raw


def digest():
    sources = [Path(f).read_text(encoding="utf8") for f in (__file__,bank.__file__)]
    return bench.fingerprint([p.digest(),*sources])


def calibration_minima(values, labels):
    if values.shape[1:] != (16,7,9) or len(values) != len(labels):
        raise ValueError("Expected sixteen templates from the previous experiment")
    mask = np.arange(16)[None,:] != labels[:,None]
    return values[mask].reshape(len(labels),15,-1).min((1,2))


def calibrate():
    folder = p.OUT/"final"
    report = json.loads((folder/"bank.json").read_text(encoding="utf8"))
    previous = json.loads((folder/"report.json").read_text(encoding="utf8"))
    if (report["lock_sha256"] != bank.LOCK or previous["lock_sha256"] != bank.LOCK
            or previous["source_sha256"] != p.digest()):
        raise ValueError("Earlier passage lock has changed")
    bounds = report["train_prediction_range"]
    minima = {m: [] for m in METHODS}
    with np.load(folder/"bank.npz",allow_pickle=False) as f:
        if not np.array_equal(f["targets"],bank.labels()):
            raise ValueError("Earlier target labels changed")
        for condition in p.FAMILIAR:
            source = {k:f[condition+"_"+k] for k in (*METHODS,"predicted") if k != CLIPPED}
            for name,values in corrected(source,bounds).items():
                minima[name].append(calibration_minima(values,f["targets"]))
    thresholds = {name:p.cutoff(scores,.1) for name,scores in minima.items()}
    fixed = previous["thresholds"][BASE]["whole10"]
    lock = dict(source_sha256=digest(), earlier_lock=bank.LOCK, bounds=bounds, fixed=fixed,
                bank10=thresholds, negative_scores_sha256=bench.fingerprint(
                    {m:np.stack(v).tolist() for m,v in minima.items()}))
    lock["lock_sha256"] = bench.fingerprint(lock)
    p.save(OUT/"lock.json",lock)
    return lock


def mix(pair, condition, index):
    seed = SEED+index
    x = pair.astype(float)/32768.
    if condition == "pink20":
        white = np.random.default_rng(seed+10000).standard_normal(p.LONG)
        frequencies = np.maximum(70.,np.fft.rfftfreq(p.LONG,1/vp.SR))
        pink = np.fft.irfft(np.fft.rfft(white)/np.sqrt(frequencies))
        return bench.normalize(bench.normalize(x[:,bench.PREFIX:])+.1*bench.normalize(pink))
    # Repeated rows only satisfy the previous five-way function signature.
    return p.waveform(x[[0,1,1,1,1]],condition,seed)[:2]


def summarize(scores,labels,positions,threshold):
    n = len(scores)
    present,absent = scores[:,0],scores[:,1]
    true = present[np.arange(n),labels]
    winner = true.reshape(n,-1).argmin(1)
    onset = (winner//9)*8+winner%9
    located = abs(onset-positions)<=1
    best = true.min((1,2))
    other = present[np.arange(15)[None,:]!=labels[:,None]].reshape(n,-1).min(-1)
    first = best+1.e-9 < other
    hit = best <= threshold
    wrong = absent <= threshold
    alarms = wrong.any((1,2,3))
    events = bank.merged(wrong)
    return dict(cutoff=threshold, passages=n, false_pages=int(alarms.sum()),
                false_merged=events, false_per_hour=events*3600/(n*p.LONG/vp.SR),
                top=int(first.sum()), target_accepted=int(hit.sum()),
                target_localized=int((located & hit).sum()),
                top_and_localized=int((first & located & hit).sum()),
                false_by_family=alarms.reshape(-1,4).sum(1).tolist(),
                correct_by_family=(first & located & hit).reshape(-1,4).sum(1).tolist())


def evaluate(generate=False):
    lock = json.loads((OUT/"lock.json").read_text(encoding="utf8"))
    expected = lock.pop("lock_sha256")
    if lock["source_sha256"] != digest() or bench.fingerprint(lock) != expected:
        raise ValueError("Validation lock changed")
    selection = bench.load_lock(bench.BASE/"develop"/"selection.json",bench.code_digest())
    if selection["selection_sha256"] != p.BENCH_LOCK:
        raise ValueError("Unexpected detector")
    if generate:
        if (OUT/"render.npz").exists():
            raise FileExistsError("Reuse fixtures without --render")
        render()
    refs,probes,meta = session()
    measurements = {c: {m:[] for m in METHODS} for c in CONDITIONS}
    gallery = bank.gallery(refs.reshape(15,3,-1))
    copies = []
    refs = refs.astype(float)/32768.
    for i,pair in enumerate(probes):
        copies.append(max(bench.max_corr(a[4*p.TICK:4*p.TICK+p.WIDTH],y[bench.PREFIX:].astype(float))
                          for a in refs for y in pair))
        for c in CONDITIONS:
            both = [corrected(bank.match(y,gallery,selection["models"][BASE]),lock["bounds"])
                    for y in mix(pair,c,i)]
            for m in METHODS:
                measurements[c][m].append(np.stack([r[m] for r in both]))
        if (i+1)%12 == 0:
            print(i+1,"contexts processed",flush=True)
    initial = [j for j in jobs() if j["context"] >= 0 and j["variant"] == 0]
    positions = np.array([j["tick"] for j in initial])
    labels = np.array([j["family"] for j in initial])
    results = dict(lock_sha256=expected, fixtures=meta, max_template_r=max(copies),
                   copy_flags=np.flatnonzero(np.array(copies)>.95).tolist(),
                   conditions={},limits="Same two synthetic probe voices. All methods reuse the "
                   "same 60 contexts and altered acoustics. The 384 seconds of negative exposure "
                   "per condition are constructed substitutions, not field material.")
    for c,methods in measurements.items():
        panel = {"fixed":{},"bank10":{}}
        for m,values in methods.items():
            data = np.stack(values)
            if not np.isfinite(data).all():
                raise ValueError("Nonfinite scores")
            panel["bank10"][m] = summarize(data,labels,positions,lock["bank10"][m])
            if m in (BASE,CLIPPED):
                panel["fixed"][m] = summarize(data,labels,positions,lock["fixed"])
        results["conditions"][c] = panel
    p.save(OUT/"report.json",results)
    np.savez_compressed(OUT/"scans.npz",labels=labels,positions=positions,
                        **{c+"_"+m:np.stack(arr) for c,v in measurements.items() for m,arr in v.items()})
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=("calibrate","test"))
    parser.add_argument("--render",action="store_true")
    args = parser.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    if args.stage == "calibrate":
        print(calibrate())
    else:
        report = evaluate(args.render)
        for condition,item in report["conditions"].items():
            for name,s in item["fixed"].items():
                print(condition,name,"false pages",s["false_pages"],
                      "accepted and localized",s["target_localized"],
                      "first, accepted and localized",s["top_and_localized"])
