"""Recovery of planted onsets in competition with a whole real release search.

One trimmed spoken digit is placed at each numeric marker. The signal is
artificial. No proposed words, speaker labels or transcript are used.
The known planted track and the 18-file search compete by the maximum of
their two scores. All real maxima are recomputed once and cached in RAM.
"""
import argparse
import json
import time

import numpy as np

from vocal_clock_search import DEST, SOURCE, SCALES, TRAIN, fit, grid, held, onset, read_times
from vocal_digits import inventory, BASE
from vocal_segments import envelopes
from vocal_short_replays import load_audio, read_csv
from vocal_scan import OUT, SR

CONDITIONS = ("clean","jitter40","jitter100","omit25","compete6","compete0",
              "noise12","noise0","clip","combined")
SEED = 101713


def carrier(y):
    x = np.interp(np.arange(2*len(y))*.5,np.arange(len(y)),y)
    return x/(np.sqrt(np.mean(x*x))+1e-12)*.07


def place(y, times, words, gains):
    result = np.zeros_like(y)
    for t,w,v in zip(times,words,gains):
        start = round(t*SR)
        if start < 0 or start+len(w)>len(result):
            raise ValueError("Out-of-bounds placement")
        result[start:start+len(w)] += v*w
    return result


def stimulus(voices, schedule, index, nominal):
    rng = np.random.default_rng([SEED,index])
    speaker = index%len(voices)
    other = (speaker+1+index//len(voices)%(len(voices)-1))%len(voices)
    rate = nominal*rng.uniform(.99,1.01)
    t = np.concatenate(list(schedule.values()))
    first = float(rng.uniform(2.,6.))
    centers = first+(t-t[0])*rate
    blank = np.zeros(round((centers[-1]+4)*SR))
    words = [voices[speaker][k] for k in rng.integers(len(voices[speaker]),size=len(t))]
    levels = 10**(rng.uniform(-6,6,len(t))/20)
    jitter = np.clip(rng.standard_normal(len(t)),-3,3)
    dropped = rng.uniform(size=len(t))<.25
    noise = rng.standard_normal(len(blank))*.07
    speech = []
    n = 0
    while n < len(blank):
        w = voices[other][rng.integers(len(voices[other]))]
        silence = np.zeros(int(rng.uniform(.025,.30)*SR))
        n += len(w)+len(silence)
        speech.extend([w,silence])
    competitor = np.concatenate(speech)[:len(blank)]
    clean = place(blank,centers,words,levels)
    yield "clean",clean,centers,rate
    yield "jitter40",place(blank,centers+.040*jitter,words,levels),centers,rate
    yield "jitter100",place(blank,centers+.10*jitter,words,levels),centers,rate
    yield "omit25",place(blank,centers,words,levels*(~dropped)),centers,rate
    yield "compete6",clean+competitor*10**(-6/20),centers,rate
    yield "compete0",clean+competitor,centers,rate
    yield "noise12",clean+noise*10**(-12/20),centers,rate
    yield "noise0",clean+noise,centers,rate
    yield "clip",np.clip(clean,-.04,.04),centers,rate
    mixture = place(blank,centers+.040*jitter,words,levels)+competitor*.5+noise*.2
    yield "combined",np.clip(mixture,-.15,.15),centers,rate


def scan(curves, stamps):
    grids = [[grid(curves,stamps,s) for s in row] for row in SCALES]
    train = np.concatenate([stamps[k] for k in TRAIN])
    feasible = [(g,s) for g,s in zip(grids,SCALES) if any(g)]
    if not feasible:
        raise ValueError("Need at least one complete clock")
    layouts, scales = zip(*feasible)
    return max(fit(curves,stamps,train,layouts,scales),key=lambda z:z[0])


def localize(curve, stamps, floor, centers):
    best = scan([curve],stamps)
    predicted = (best[2]+1.5)*.01
    last = predicted+best[3]*(stamps["tail"][-1]-stamps["whistle"][0])
    err = max(abs(predicted-centers[0]),abs(last-centers[-1]))
    score = float(np.mean(sum(held([curve],stamps,best).values(),[])))
    return dict(best=best[0], fit_rate=best[3], test_score=score, alignment_error_s=float(err),
                localized=bool(err<=.15), recovered=bool(err<=.15 and best[0]>floor+1e-6))


def run(n):
    stamps = read_times(SOURCE)
    start = time.monotonic()
    _,(x,a) = inventory(BASE)
    voices = [[carrier(w) for w in x[10*i:10*i+10]+a[10*i:10*i+10]] for i in range(6)]
    curves = [onset(envelopes(load_audio(r,int(r["selected_channel"])))[0]["mid"])
              for r in read_csv(OUT/"inventory.csv") if float(r["seconds"])>=35]
    real = scan(curves, stamps)
    records = []
    DEST.mkdir(parents=True, exist_ok=True)
    print("Real comparator",real,flush=True)
    for i in range(n):
        for nominal in (1.,.5):
            for name,y,centers,rate in stimulus(voices,stamps,i,nominal):
                curve = onset(envelopes(y)[0]["mid"])
                result = localize(curve,stamps,real[0],centers)
                records.append(dict(index=i, speaker=i%6, nominal=nominal, rate=rate,
                                    case=name,**result))
        if (i+1)%6==0 or i+1==n:
            obj = dict(seed=SEED, trials=i+1, competitor=real, records=records)
            (DEST/f"power_{n}.json").write_text(json.dumps(obj,allow_nan=False)+"\n")
            print(i+1, round(time.monotonic()-start,1),flush=True)
    for nominal in (1.,.5):
        for case in CONDITIONS:
            r = [v for v in records if v["case"]==case and v["nominal"]==nominal]
            print(nominal,case,sum(x["localized"] for x in r), sum(x["recovered"] for x in r),
                  round(float(np.median([x["test_score"] for x in r])),3))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--trials",type=int,default=120)
    run(p.parse_args().trials)
