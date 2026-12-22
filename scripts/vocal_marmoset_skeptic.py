"""Independent endpoint audit, Wewhare, Burkart & Wierucka, iScience (2026).

CC BY 4.0, doi:10.1016/j.isci.2026.118484 and doi:10.5281/zenodo.24377091.
Use the same unmodified CSV as vocal_marmoset.py. Run from the project root.
Derives conditional paths from complete words. Fits the baseline by Newton
updates. The extra constraints are post hoc sensitivities on this corpus.
Shared run orders are not evidence that two recordings are copies.
"""
from collections import Counter, defaultdict
import csv
from functools import lru_cache
from hashlib import sha256
from itertools import groupby, product
import json
from math import prod, factorial

import numpy as np
import vocal_marmoset as src
import vocal_marmoset_power as original

DEST = src.DEST.with_name("marmoset_skeptic.json")
LABELS = "AKPRST"
K = len(LABELS)
OFF = ~np.eye(K,dtype=bool)


def runs(word):
    return "".join(k for k,_ in groupby(word))


def lengths(word):
    return tuple(len(list(g)) for _,g in groupby(word))


def table(word):
    out = np.zeros((K,K),int)
    for a,b in zip(word,word[1:]):
        out[LABELS.index(a),LABELS.index(b)] += 1
    return out


@lru_cache(None)
def paths(word):
    """Enumerate complete words with the same symbol counts and diagonal."""
    count = Counter(word)
    need = Counter(a for a,b in zip(word,word[1:]) if a==b)
    def walk(prefix):
        if len(prefix)==len(word):
            if not any(need.values()):
                yield prefix
            return
        for x in count:
            repeat = prefix.endswith(x)
            if count[x] and (not repeat or need[x]):
                count[x] -= 1
                if repeat:
                    need[x] -= 1
                yield from walk(prefix+x)
                if repeat:
                    need[x] += 1
                count[x] += 1
    return tuple(walk(""))


def generator(words):
    """Rebuild the repeat-only chain directly from empirical frequencies."""
    initial = np.array([sum(w[0]==s for w in words)+.5 for s in LABELS])
    initial /= initial.sum()
    t = sum(map(table,words))
    arrivals = t.sum(0)+.5
    q = arrivals/arrivals.sum()
    p = (t.diagonal()+4*q)/(t.sum(1)+4)
    other = arrivals-t.diagonal()
    w = other/other.sum()
    mat = np.diag(p)+(1-p)[:,None]*(w*OFF)/(1-w)[:,None]
    return initial,mat,w


def check_chain(words):
    """For each full conditioned word the chain probability is proportional to
    start[first]/weight[first] times (1-weight[last])/(1-self[last]).
    All other factors are determined by symbol and self-transition counts.
    """
    start,chain,w = generator(words)
    stats = Counter()
    error = 0.
    tv = 0.
    for word,n in Counter(words).items():
        stats["unique_words"] += 1
        stats["candidate_multiset_words"] += factorial(len(word))//prod(
            factorial(x) for x in Counter(word).values())
        for fixed in (False,True):
            strings = [v for v in paths(word)
                       if not fixed or (v[0]==word[0] and v[-1]==word[-1])]
            tables = np.stack([table(v) for v in strings])
            first = [LABELS.index(v[0]) for v in strings]
            last = [LABELS.index(v[-1]) for v in strings]
            mass = start[first]*(chain**tables).prod((1,2))
            factor = (start[first]/w[first])*(1-w[last])/(1-chain[last,last])
            p = mass/mass.sum()
            error = max(error,float(abs(p-factor/factor.sum()).max()))
            if fixed and np.ptp(p)>1e-10:
                raise ArithmeticError("Unbalanced endpoints")
            if not fixed:
                distance = .5*abs(p-1/len(p)).sum()
                tv += n*distance
                stats["nonuniform_files"] += n*int(distance>1e-10)
            t,q = original.support(word,fixed,start,chain)
            def merge(rows,weights):
                out = Counter()
                for row,x in zip(rows,weights):
                    out[tuple(row.ravel())] += x
                return out
            a,b = merge(t,q),merge(tables,p)
            if set(a)!=set(b):
                raise ValueError("Different reachable transition tables")
            error = max(error,float(max(abs(a[k]-b[k]) for k in a)))
    refstart,refchain = original.generator(src.load(src.SOURCE))
    error = max(error,float(abs(start-refstart).max()),float(abs(chain-refchain).max()))
    if error>1e-10:
        raise ArithmeticError("Generator or conditioning mismatch")
    return dict(stats, mean_total_variation=float(tv/len(words)), max_error=error)


def fit(switches):
    """Alternative Newton fit in K-1 unconstrained log weights."""
    arrivals = switches.sum(0)+.5
    choices = np.vstack([OFF,np.ones(K,bool)])
    sizes = np.r_[switches.sum(1),K*.5]
    theta = np.log(arrivals/arrivals[-1])
    for _ in range(80):
        w = np.exp(theta-theta.max())
        p = choices*w
        p /= p.sum(axis=1,keepdims=True)
        expected = sizes @ p
        score = arrivals-expected
        if abs(score).max()<1e-10:
            return w/w.sum()
        info = np.diag(expected)-(p.T*sizes) @ p
        theta[:-1] += np.linalg.solve(info[:-1,:-1],score[:-1])
    raise ArithmeticError("Choice fit failed")


def admissible(word):
    """Every retained run order has identical multiplicity in full strings."""
    strings = [s for s in paths(word) if s[0]==word[0] and s[-1]==word[-1]]
    groups = Counter(map(runs,strings))
    if len(set(groups.values()))!=1:
        raise ArithmeticError("Unequal multiplicities")
    block = {runs(v) for v in strings if lengths(v)==lengths(word)}
    return tuple(sorted(groups)),block,next(iter(groups.values()))


def orbit(rows):
    """Return possible changes to transition counts, with exact multiplicity."""
    details = []
    choices, counts, indices, valid = [],[],[],[]
    for i,r in enumerate(rows):
        seqs,permitted,mult = admissible(r.word)
        # Self counts cancel in the difference of run-order transition counts.
        diffs = np.array([table(s)-table(runs(r.word)) for s in seqs])
        if not diffs.any():
            continue
        unique,idx,cnt = np.unique(diffs.reshape(len(seqs),-1),axis=0,
                                   return_inverse=True,return_counts=True)
        indices.append(i)
        counts.append(cnt)
        choices.append(unique)
        valid.append((seqs,idx,permitted))
        details.append(dict(file_index=i,word=r.word,template=runs(r.word),
                            composition_factor=mult,runs=len(seqs),tables=len(unique)))
    size = prod(map(len,choices))
    total = prod(int(c.sum()) for c in counts)
    if not choices or size>200000 or total>2_000_000:
        raise ValueError("Unexpected orbit size")
    grid = np.array(list(product(*(range(len(v)) for v in choices))),int)
    base = np.prod([x[grid[:,j]] for j,x in enumerate(counts)],axis=0)
    if base.sum()!=total:
        raise ArithmeticError("Lost order multiplicity")
    shrunk = []
    for j,(_,mapping,perm) in enumerate(valid):
        ok = [s in perm for s in valid[j][0]]
        freq = np.bincount(mapping[ok],minlength=len(choices[j]))
        shrunk.append(freq[grid[:,j]])
    weights = {"uniform":base, "ordered_run_lengths":np.prod(shrunk,axis=0)}
    for mode in ("recording","caller"):
        # Condition on equal observed run templates for repeated templates
        # within one caller, optionally also requiring a common recording.
        tied = defaultdict(list)
        for j,i in enumerate(indices):
            r = rows[i]
            key = (runs(r.word),r.caller,r.recording if mode=="recording" else None)
            tied[key].append(j)
        v = np.ones(len(grid),int)
        for group in tied.values():
            a = group[0]
            v *= counts[a][grid[:,a]]
            for j in group[1:]:
                if not np.array_equal(choices[j],choices[a]) or valid[j][0]!=valid[a][0]:
                    raise ArithmeticError("Incompatible template")
                v *= (grid[:,j]==grid[:,a])
        weights[mode+"_tied"] = v
    return details,indices,choices,grid,weights


def matrices(rows,subject,published):
    """Leave out both animals of the test dyad or just the focal animal."""
    raw = np.stack([table(r.word).ravel() for r in rows])
    masses = np.array([r.copies if published else 1 for r in rows])
    groups = sorted({(r.caller,) if subject else r.dyad for r in rows})
    train,test = [],[]
    for held in groups:
        train.append([int(set(held).isdisjoint(r.dyad)) for r in rows])
        chosen = np.array([((r.caller,) if subject else r.dyad)==held for r in rows])
        sizes = Counter()
        for i in np.flatnonzero(chosen):
            sizes[rows[i].recording] += raw[i].sum()*masses[i]
        test.append([1/(len(sizes)*sizes[r.recording]) if use else 0.
                     for use,r in zip(chosen,rows)])
    tr,te = np.array(train)*masses,np.array(test)*masses
    if not np.allclose((te @ raw).sum(1),1):
        raise ArithmeticError("Misweighted recordings")
    return raw,tr,te


def measure(rows,indices,choices,grid,subject=False,published=False):
    """For fixed endpoints both destination frequencies and choice fits are
    constant in each fold, but the full transition table must be refitted.
    """
    raw,tr,te = matrices(rows,subject,published)
    answer = np.zeros((len(grid)+1,2))
    for a,b in zip(tr,te):
        base = (a @ raw).reshape(K,K)*OFF
        weights = np.array([base.sum(0)+.5,fit(base)])
        prior = weights[:,None,:]*OFF
        prior /= prior.sum(2,keepdims=True)
        mass = (base.sum(1)+4)[None,:,None]*prior
        denom = mass[:,OFF]
        numer = 4*prior[:,OFF]
        train = np.tile(base[OFF],(len(grid)+1,1))
        test = np.tile((b @ raw).reshape(K,K)[OFF],(len(grid)+1,1))
        for j,i in enumerate(indices):
            if a[i] or b[i]:
                shift = choices[j][:,OFF.ravel()][grid[:,j]]
                train[1:] += a[i]*shift
                test[1:] += b[i]*shift
        for m in (0,1):
            # A run-order change alters both estimates and held-out counts.
            log = np.log2((train+numer[m])/denom[m])
            answer[:,m] += np.einsum("ij,ij->i",log,test)
    return answer/len(tr)


def rank(y,weight):
    n = int(weight.sum())
    if not n:
        raise ValueError("Empty null distribution")
    x = y[1:]
    extreme = int(weight[x>=y[0]-1e-10].sum())
    order = np.argsort(x)
    median = x[order[np.searchsorted(np.cumsum(weight[order]),(n+1)//2)]]
    return dict(observed=float(y[0]),lower_median=float(median),
                extreme=extreme,total=n,tail=extreme/n)


def replace_endpoints(previous,results,mode):
    """How would the original Holm family change if four draws became exact?

    Each scenario replaces the same four tests. The alternative conditions
    were considered after seeing the data, so these are scenario diagnostics.
    """
    indexed = []
    for t in previous:
        label = None
        value = t["tail"]
        if t["control"]=="runs_and_ends":
            label = t["holdout"]+("_published" if t["source_weight"]=="published" else "_unique")
            value = results[label]["counts"][mode]["tail"]
        indexed.append((value,label))
    out = {}
    adjusted = 0.
    for i,(p,key) in enumerate(sorted(indexed,key=lambda t:t[0])):
        adjusted = min(1.,max(adjusted,(len(indexed)-i)*p))
        if key is not None:
            out[key] = adjusted
    return out


def run():
    digest = sha256(src.SOURCE.read_bytes()).hexdigest()
    if digest!=src.SHA:
        raise ValueError("Unexpected source")
    rows = src.load(src.SOURCE)
    with src.SOURCE.open(encoding="utf-8-sig") as source:
        original_rows = list(csv.DictReader(source))
    byname = {}
    for item in original_rows:
        byname.setdefault(item["0"],item)
    if list(byname)!=[r.source for r in rows]:
        raise ValueError("Source order changed")
    generator_audit = check_chain([r.word for r in rows])
    details,indices,choices,grid,weights = orbit(rows)
    for row,i in zip(details,indices):
        row["sequence_id"] = int(byname[rows[i].source]["sequence_id"])
    report = dict(sha256=digest,files=len(rows),configurations=len(grid),
                  generator=generator_audit, changing=details,
                  recordings=len({rows[i].recording for i in indices}),
                  callers=len({rows[i].caller for i in indices}),
                  limits="Post hoc. Equal-template ties couple observed repeated run "
                         "patterns. Ordered run lengths conditions on the entire vector "
                         "of observed run sizes. No adjustment across sensitivities.",
                  analyses={})
    for held,weight in product(("dyad","subject"),("unique","published")):
        y = measure(rows,indices,choices,grid,held=="subject",weight=="published")
        report["analyses"][held+"_"+weight] = {
            metric:{k:rank(y[:,j],w) for k,w in weights.items()}
            for j,metric in enumerate(("counts","choice"))}
    if src.DEST.exists():
        earlier = json.loads(src.DEST.read_text(encoding="utf8"))
        if earlier["sha256"]!=digest or len(earlier["tests"])!=24:
            raise ValueError("Unexpected marmoset_order input")
        report["original_family_sha256"] = sha256(src.DEST.read_bytes()).hexdigest()
        report["hypothetical_holm_replacement"] = {
            k:replace_endpoints(earlier["tests"],report["analyses"],k) for k in weights}
    return report


if __name__=="__main__":
    result = run()
    DEST.parent.mkdir(parents=True,exist_ok=True)
    DEST.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf8")
    print(result["generator"])
    for mode,panel in result["analyses"].items():
        for m,tests in panel.items():
            print(mode,m,tests["uniform"]["observed"],
                  [(k,t["extreme"],t["total"],round(t["tail"],6)) for k,t in tests.items()])
