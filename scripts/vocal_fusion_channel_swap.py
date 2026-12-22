"""Separate peak timing choices and spectral channel choices on both clocks.

Run after vocal_fusion_attribution.py. Reuse all original exclusions, runs,
eight-class model and predictor. The sixteen cells per method are deterministic
perturbations of two files, never independent evidence. Time indices remain
fixed when replacing spectra. No lag tuning. Some changes may therefore
reflect delays between channels or the spectra of background sounds.
"""
import itertools
import json

import numpy as np

import vocal_fusion_attribution as v
from vocal_fusion_attribution import A, B, bins, field, skeptic

OUTPUT = field.DEST/"channel_swap.json"
METHODS = ("spec40","combined","env2","env4")
AXES = ("train_centers","train_spectrum","test_centers","test_spectrum")


def swap(rows,power,model):
    """Substitute spectra without changing the included times or their grouping."""
    t = np.asarray([r["time"] for r in rows])
    ix = np.rint((t*bins.SR-bins.WIN/2)/bins.HOP).astype(int)
    if not len(t) or ix.min()<0 or ix.max()>=len(power):
        raise ValueError("Missing timing support")
    values = bins.hellinger(power[ix])
    codes = bins.identify(values,np.asarray(model["centers"]),model["gate2"])[0]
    return [dict(time=r["time"],run=r["run"],bin=int(k)) for r,k in zip(rows,codes)]


def contrast(x):
    """Main effects averaged over all other choices and single-axis changes."""
    if x.shape!=(2,2,2,2,2) or not np.isfinite(x).all():
        raise ValueError("Expected all 16 paired gain vectors")
    out = {}
    for axis,name in enumerate(AXES):
        delta = np.diff(x,axis=axis).reshape(-1,2)
        out[name] = dict(mean=delta.mean(0).tolist(),minimum=delta.min(0).tolist(),
                         maximum=delta.max(0).tolist(),at_selected=delta[0].tolist(),
                         at_alternate=delta[-1].tolist())
    return out


def measured(rows):
    x = np.zeros((2,2,2,2,2))
    for keys in itertools.product((0,1),repeat=4):
        left,right = rows[A][keys[:2]],rows[B][keys[2:]]
        x[keys] = skeptic.gains(left,right)
    return dict(gains=x.tolist(),effects=contrast(x),
                counts={k:[int(d[(i,i)].sum()) for i in (0,1)] for k,d in rows.items()})


def run():
    inv,_,events,seal = field.read_cache()
    data = json.loads(skeptic.SOURCE.read_text())
    attribution = json.loads(v.OUTPUT.read_text())
    if seal!=attribution["events"] or skeptic.digest(skeptic.SOURCE)!=attribution["bin_hash"]:
        raise ValueError("Timing data or bin projection changed")
    model = data["models"][str(skeptic.K)]
    table = {m:{A:{},B:{}} for m in METHODS}
    for center in (0,1):
        seq = v.project(inv,{k:events[k][center] for k in (A,B)},data,center)
        for name in (A,B):
            row = inv[name]
            for side in (0,1):
                wave = v.load_audio(row,int(row["selected_channel"])^side)
                _,p = bins.envelopes(wave)
                for m in METHODS:
                    projected = swap(seq[name][m],p,model)
                    if center==side:
                        if [r["bin"] for r in seq[name][m]] != [r["bin"] for r in projected]:
                            raise ValueError("Original bin sequence changed")
                    table[m][name][center,side] = skeptic.observed(skeptic.sequences(projected))
    result = dict(seal=seal,attribution=skeptic.digest(v.OUTPUT),axes=AXES,
                  units=["bits versus unigram","bits versus repeat"],
                  limits="0 selected and 1 alternative for each axis. Same clocks, fixed masks, "
                         "no lag fitting. Perturbation sensitivity only. No independent validation.",
                  methods={m:measured(tbl) for m,tbl in table.items()})
    for m,summary in result["methods"].items():
        gains = np.array(summary["gains"])
        for side,label in enumerate(("selected","alternate")):
            old = attribution["cases"][label][m]["energy"]["all"]
            np.testing.assert_allclose(gains[(side,)*4],[old["per_transition"],
                                                       old["per_transition_vs_repeat"]],atol=1e-12)
    field.write_once(OUTPUT,result)
    return result


if __name__=="__main__":
    panel = run()
    for method,report in panel["methods"].items():
        print(method)
        for axis,stats in report["effects"].items():
            print(axis,[round(stats[k][0],4) for k in ("mean","minimum","maximum","at_selected")])
