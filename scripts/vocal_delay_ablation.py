"""Cross-fit delay and gain separately, and compare with native-rate estimates.

Hold out alternating 100 ms slices as in vocal_stereo_delay. Report the gain
from local delay after a fixed-lag fit in which gain can already vary locally.
Validate per-second delay against an independent first-difference calculation
at 44.1 kHz. Counts are diagnostic; both measurements use the same recording.
"""
import csv
import json
import numpy as np

import vocal_stereo_delay as sd
from vocal_native_check import native, SR as NATIVE


def test_model(stats, varying_lag, varying_gain):
    count = len(stats)
    risks = []
    for fold in (0,1):
        fit = stats[:,fold]
        test = stats[:,1-fold]
        lag, _ = sd.fit(fit if varying_lag else fit.sum(axis=0,keepdims=True))
        index = np.arange(count), np.broadcast_to(lag, count)
        xx, _, xy = fit[index].T
        if varying_gain:
            gain = xy / np.maximum(xx,1e-12)
        else:
            gain = xy.sum()/max(1e-12,xx.sum())
        aa, bb, ab = test[index].T
        risks.append((bb + gain**2 * aa - 2*gain*ab, bb))
    sse, target = np.sum(risks,axis=(0,2))
    return float(1-sse/target) if target > 1.e-9 else None


def native_lag(x, sr=NATIVE):
    """First differences and native FFT correlation, center 90 ms of each slice."""
    if sr%10 or x.ndim != 2 or x.shape[1] != 2 or sr < 8000:
        raise ValueError("Expected two-channel audio and compatible sample rate")
    end = len(x)//sr
    width = sr//10
    edge = sr//200
    n = 1 << (2*width-1).bit_length()
    delay = np.arange(-round(sr*.00125), round(sr*.00125)+1)
    lag, confidence = [], []
    for start in range(0,end,4):
        raw = x[start*sr:min(start+4,end)*sr].reshape(-1,5,2,width,2)
        data = np.diff(raw.astype(float),axis=3)
        a, b = data[...,0].copy(), data[...,1]
        a[...,:edge] = 0
        a[...,-edge:] = 0
        corr = np.fft.irfft(np.fft.rfft(a,n).conj()*np.fft.rfft(b,n),n)[...,delay].sum(axis=1)
        power = np.concatenate([np.zeros((*b.shape[:-1],1)), (b*b).cumsum(axis=-1)],axis=-1)
        yy = (power[...,width-1-edge+delay] - power[...,edge+delay]).sum(axis=1)
        xx = (a*a).sum(axis=(1,3))[...,None]
        r = corr/np.sqrt(np.maximum(xx*yy,1e-25))
        pick = abs(r).argmax(axis=2)
        lag.extend(delay[pick])
        confidence.extend(abs(r).max(axis=2))
    return np.array(lag), np.array(confidence)


def match(details, lags, confidence, sr=NATIVE):
    src = np.array([d["start_s"] for d in details], int)
    analysis = np.array([d["fit_lags"] for d in details])
    possible = confidence[src] >= .5
    if not possible.any():
        return dict(valid=0)
    delta = np.abs(lags[src]/sr - analysis/sd.SR)*1000000
    return dict(valid=int(possible.sum()), within_100us=int((delta[possible] <= 100).sum()),
                median_us=float(np.median(delta[possible])), all_folds=int(possible.size))


def run():
    with (sd.OUT/"inventory.csv").open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    result = {}
    for row in rows:
        if row["role"] != "target" or int(row["channels"]) != 2:
            continue
        x = native(row)
        native_lags, reliability = native_lag(x)
        waveform = np.column_stack([sd.decode(sd.ROOT/row["path"], i) for i in range(2)])
        stats = sd.moments(waveform)
        _, per_second = sd.evaluate(stats,np.arange(len(stats)))
        record = {("local_lag" if l else "fixed_lag")+("_local_gain" if g else "_fixed_gain"):
                  test_model(stats,l,g) for l in (False,True) for g in (False,True)}
        record.update(native_match=match(per_second,native_lags,reliability),
                      source_sha256=row["sha256"])
        result[row["id"]] = record
        print(row["id"],record,flush=True)
    (sd.OUT/"delay_ablation.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")


if __name__ == "__main__":
    run()
