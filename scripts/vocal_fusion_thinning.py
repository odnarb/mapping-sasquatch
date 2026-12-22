"""Could losing training transitions alone explain the channel sensitivity?

Run after vocal_fusion_channel_swap.py. Hold the spectra on both tracks and
test times fixed to the original choice. Remove already counted training
edges without connecting adjacent fragments. Compare alternative times,
equal-count random edge selections and every cyclic contiguous edge subset.
A paired analysis uses only edges adjacent in both training timelines, with
both centers within 30 ms. This is descriptive conditioning, not inference.
"""
import json

import numpy as np

import vocal_fusion_channel_swap as c
from vocal_fusion_channel_swap import A, B, bins, field, skeptic

OUTPUT = field.DEST/"thinning.json"
DRAWS = 9999
SEED = 454331
K = skeptic.K


def encoding(rows):
    """Flatten the pair code only on adjacent edges of the same run."""
    times = np.array([r["time"] for r in rows])
    labels = np.array([r["bin"] for r in rows],int)
    if (not len(rows) or labels.min()<0 or labels.max()>=K
            or np.any(np.diff(times)<.08-1e-7)):
        raise ValueError("Expected ordered peaks and valid class labels")
    left = np.flatnonzero(np.diff([r["run"] for r in rows])==0)
    return times,left,K*labels[left]+labels[left+1]


def histogram(groups):
    """Grouped counts. The endpoints of different edges are never joined."""
    if groups.ndim!=2 or groups.shape[1]<1:
        raise ValueError("Need nonempty edge sets")
    g = groups+np.arange(len(groups))[:,None]*K**2
    return np.bincount(g.ravel(),minlength=K**2*len(g)).reshape(-1,K,K)


def shared(x,y):
    """Keep only paired adjacent edges. A gap in either timeline excludes it."""
    a,i,p = x
    b,j,q = y
    ai,bj = field.a.pair(a,b)
    to = np.full(len(a),-1,int)
    to[ai] = bj
    index = np.full(len(b),-1,int)
    index[j] = np.arange(len(j))
    hit = np.flatnonzero((to[i]>=0)&(to[i+1]==to[i]+1))
    right = index[to[i[hit]]]
    return hit[right>=0],right[right>=0]


def gains(train,test):
    x = histogram(train)
    return skeptic.gains(x,np.broadcast_to(test,x.shape))


def distribution(train,test,observed):
    value = gains(train,test)
    return dict(subsets=len(value),
                quantiles=np.quantile(value,[.025,.50,.975],axis=0).tolist(),
                at_or_below_alternate=(value<=observed+1e-9).sum(0).tolist())


def analyze(first,second,test,seed):
    left,right = encoding(first),encoding(second)
    x,y = left[2],right[2]
    n,m = len(x),len(y)
    if not 0<m<=n:
        raise ValueError("Need a shorter alternative training stream")
    base = gains(x[None,:],test)[0]
    alt = gains(y[None,:],test)[0]
    ix,iy = shared(left,right)
    paired = dict(count=len(ix),same_codes=int((x[ix]==y[iy]).sum()))
    if len(ix):
        values = gains(np.stack([x[ix],y[iy]]),test)
        paired.update(selected=values[0].tolist(),alternate=values[1].tolist(),
                      difference=(values[1]-values[0]).tolist())
    rng = np.random.default_rng(seed)
    random = x[np.argsort(rng.random((DRAWS,n)),axis=1)[:,:m]]
    cyclic = x[(np.arange(m)+np.arange(n)[:,None])%n]
    return dict(counts=[n,m],selected=base.tolist(),alternate=alt.tolist(),shared=paired,
                random=distribution(random,test,alt),cyclic=distribution(cyclic,test,alt))


def run():
    inv,_,events,seal = field.read_cache()
    old = json.loads(c.OUTPUT.read_text())
    attribution = json.loads(c.v.OUTPUT.read_text())
    if (old["seal"]!=seal or old["attribution"]!=skeptic.digest(c.v.OUTPUT)
            or attribution["bin_hash"]!=skeptic.digest(skeptic.SOURCE)):
        raise ValueError("Input comparison has changed")
    data = json.loads(skeptic.SOURCE.read_text())
    model = data["models"][str(K)]
    selected,alt = [c.v.project(inv,{k:events[k][i] for k in (A,B)},data,i)
                    for i in (0,1)]
    row = inv[A]
    _,p = bins.envelopes(c.v.load_audio(row,int(row["selected_channel"])))
    results = dict(seal=seal,source=skeptic.digest(c.OUTPUT),seed=SEED,draws=DRAWS,
                   units=old["units"],quantiles=[.025,.5,.975],methods={},
                   limits="Selected spectra on both sides. Test timestamps fixed. Each training "
                          "edge keeps both original endpoints. Random subsets assume edges can "
                          "be thinned equally. Cyclic subsets index edges, not elapsed time. "
                          "Descriptive only. No new independent material or tests.")
    for j,m in enumerate(c.METHODS):
        test = skeptic.observed(skeptic.sequences(selected[B][m]))
        projection = c.swap(alt[A][m],p,model)
        output = analyze(selected[A][m],projection,test,[SEED,j])
        for i,key in enumerate(("selected","alternate")):
            expected = old["methods"][m]["gains"][i][0][0][0]
            np.testing.assert_allclose(output[key],expected,atol=1e-12)
        results["methods"][m] = output
    field.write_once(OUTPUT,results)
    return results


if __name__=="__main__":
    for method,value in run()["methods"].items():
        print(method,value)
