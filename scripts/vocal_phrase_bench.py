"""Can a fixed phrase detector transfer to a new synthetic voice and new words?

Run at repo root, in order (Windows only for --render, local WinRT voices):
    python -B scripts/vocal_phrase_bench.py develop --render
    python -B scripts/vocal_phrase_bench.py final --render
Omit --render to reuse frozen private fixtures. No field audio, playback or
listener data. Keep the two stages separate. New phrase families still need
positive templates. A synthetic voice profile is not a human participant.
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

from vocal_absence import max_corr
from vocal_matched_phrase import FRAMES, INDEX, LENGTH, STARTS, normalize
import vocal_phrase as vp

BASE = vp.OUT / "phrase_bench"
SEED = 924028
VOICE = {"anchor": "Microsoft Zira", "develop": "Microsoft David", "final": "Microsoft Mark"}
# Each entry is a target followed by two rhyming substitutions. Each
# sentence slot is filled with all five variants, one rendered at a time.
FAMILIES = {
    "develop": (
        "red moon bed noon", "green bean clean mean", "slow train snow drain",
        "dark road park load", "cold rain gold lane", "free night tree light",
    ),
    "final": (
        "wide gate ride date", "high tide sigh side", "black pine slack line",
        "bright star right scar", "long day song bay", "tall hat ball cat",
        "thin cup tin pup", "small key stall tea",
    ),
}
CARRIERS = {
    "anchor": (
        "Those observing entered the code {} into the system.",
        "The announcer recited {} before the break.",
        "As a check she whispered {} into her radio.",
    ),
    "develop": (
        "The librarian found {} written inside the cover.",
        "The other person chose {} at the beginning.",
        "My brother said {} to the class.",
        "Do you remember {} from the first lesson?",
        "Several students marked {} on the wall.",
        "The supervisor heard {} over the loudspeaker.",
        "They would always try {} at the end.",
        "My favorite example of {} was the first one.",
    ),
    "final": (
        "Yesterday we repeated {} seven times.",
        "The second message contained {} near the end.",
        "I could make out {} but nothing else.",
        "The team decided on {} for their answer.",
        "The photographer noticed {} on the envelope.",
        "Here is the phrase {} as we learned it.",
        "Anyone who hears {} should stay outside.",
        "The newspaper printed {} in the headline.",
        "I told her to use {} for the first test.",
        "The first example reads {} in the margin.",
        "Our instructor wrote {} across the board.",
        "Did you catch {} during the concert?",
    ),
}
ROLES = ("target", "swapped", "change_first", "change_second", "change_both")
DEGRADED = ("white12", "room", "room_pink6")
STRESS = "new_room_pink0"
PREFIX = round(.4*vp.SR)
COPY_LIMIT = .95
FALSE_CAP = .10


def jobs(stage):
    """Everything within a five-variant block shares its carrier, rate and offset."""
    for family, line in enumerate(FAMILIES[stage]):
        a, b, c, d = line.split()
        words = [a+" "+b, b+" "+a, c+" "+b, a+" "+d, c+" "+d]
        for split in ("anchor", stage):
            for i, pattern in enumerate(CARRIERS[split]):
                # Guard material for the convolution pre-roll and crop. Both
                # ends are identical for every sentence, including controls.
                pattern = "Begin now. "+pattern+" That is all."
                if split == "anchor":
                    rate, step = (.97, 1., 1.03)[i], 4
                else:
                    rate = (.9, 1., 1.1, 1.)[(i+family//4) % 4]
                    step = 3+(i+family) % 4
                for variant, phrase in enumerate(words[:1] if split == "anchor" else words):
                    pos = pattern.index("{}")
                    yield dict(id=f"{family}-{split}-{i}-{variant}", family=family, split=split,
                               variant=variant, carrier=i, voice=VOICE[split], rate=rate,
                               text=pattern.format(phrase), start=pos, after=pos+len(phrase)+1,
                               second=pos+phrase.index(" ")+1, step=step)


SYNTH = r"""
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$type = [Windows.Media.SpeechSynthesis.SpeechSynthesizer,Windows.Media.SpeechSynthesis,ContentType=WindowsRuntime]
$streamType = [Windows.Media.SpeechSynthesis.SpeechSynthesisStream,Windows.Media.SpeechSynthesis,ContentType=WindowsRuntime]
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() |
    Where-Object { $_.Name -eq "AsTask" -and $_.IsGenericMethod -and $_.GetGenericArguments().Count -eq 1 -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq "IAsyncOperation"+[char]96+"1" } |
    Select-Object -First 1
$asTask = $asTask.MakeGenericMethod($streamType)
$base = $env:PHRASE_BENCH
$jobs = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $base "design.json") | ConvertFrom-Json
$s = $type::new()
try {
    foreach ($job in $jobs) {
        if ($s.Voice.DisplayName -ne $job.voice) {
            $match = @($type::AllVoices | Where-Object { $_.DisplayName -eq $job.voice -and $_.Language -eq "en-US" })
            if ($match.Count -ne 1) { throw ("Need installed offline voice "+$job.voice) }
            $s.Voice = $match[0]
        }
        $s.Options.SpeakingRate = $job.rate
        $s.Options.IncludeWordBoundaryMetadata = $true
        $task = $asTask.Invoke($null,@($s.SynthesizeTextToStreamAsync($job.text)))
        $tts = $task.GetAwaiter().GetResult()
        $track = $tts.TimedMetadataTracks | Where-Object { $_.Id -eq "SpeechWord" } | Select-Object -First 1
        $times = @{}
        foreach ($cue in $track.Cues) {
            $times[[int]$cue.StartPositionInInput] = [int][Math]::Round($cue.StartTime.TotalSeconds * 16000)
        }
        $t = @($times[[int]$job.start], $times[[int]$job.second], $times[[int]$job.after])
        if ($t -contains $null) { throw ("Missing marker for "+$job.id) }
        $reader = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($tts)
        $file = [IO.File]::Create((Join-Path $base ($job.id+".wav")))
        try { $reader.CopyTo($file) } finally { $reader.Dispose(); $file.Dispose() }
        Write-Output ($job.id + " " + ($t -join " "))
    }
} finally {
    $s.Dispose()
}
"""


def render(folder, stage):
    """Render all phrases in a single session. Save only the cropped PCM and metadata."""
    design = list(jobs(stage))
    with TemporaryDirectory(dir=folder) as tmp:
        root = Path(tmp)
        (root/"design.json").write_text(json.dumps(design), encoding="utf8")
        output = subprocess.check_output(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", SYNTH],
            env=dict(os.environ, PHRASE_BENCH=str(root.resolve())), text=True)
        times = {s.split()[0]: list(map(int, s.split()[1:])) for s in output.splitlines()}
        pcm, marks = [], []
        for row in design:
            with wave.open(str(root/(row["id"]+".wav"))) as f:
                if (f.getframerate(), f.getnchannels(), f.getsampwidth()) != (vp.SR, 1, 2):
                    raise ValueError("Expected 16 kHz mono signed PCM16")
                y = np.frombuffer(f.readframes(f.getnframes()), dtype="<i2")
            a, b, c = times[row["id"]]
            start = a-row["step"]*vp.STEP*vp.FRAME
            if not 0 <= start-PREFIX <= start <= a < b < c <= start+LENGTH <= len(y):
                raise ValueError(f"Insufficient context for {row['id']} at {a,b,c}, length {len(y)}")
            pcm.append(y[start-PREFIX:start+LENGTH])
            marks.append([a, b, c])
    np.savez_compressed(folder/"render.npz", pcm=np.stack(pcm), marks=np.array(marks),
                        design=json.dumps(design, sort_keys=True))


def read_session(folder, stage):
    with np.load(folder/"render.npz", allow_pickle=False) as f:
        spec = list(jobs(stage))
        if json.loads(str(f["design"])) != spec:
            raise ValueError("Design mismatch. Do not mix fixture versions.")
        pcm, marks = f["pcm"], f["marks"]
    if pcm.shape != (len(spec), PREFIX+LENGTH) or marks.shape != (len(spec), 3):
        raise ValueError("Wrong number or shape of fixtures")
    if pcm.dtype != np.dtype("<i2") or not np.issubdtype(marks.dtype, np.integer):
        raise ValueError("Expected PCM16 and integer sample markers")
    origin = marks[:, 0]-np.array([j["step"] for j in spec])*vp.STEP*vp.FRAME
    if (np.any(np.diff(marks, axis=1) <= 0) or (origin < PREFIX).any()
            or (marks[:, 2]-origin > LENGTH).any()):
        raise ValueError("Bad word timing metadata")
    if len(set(hashlib.sha256(y).digest() for y in pcm)) != len(pcm):
        raise ValueError("Duplicate PCM block")
    return pcm, marks


def room_response(seed, severe=False):
    """Synthetic early reflections and a diffuse tail. No field-room fit."""
    rng = np.random.default_rng(seed)
    time = np.arange(PREFIX)/vp.SR
    rt60 = .39 if severe else .27
    tail = rng.standard_normal(PREFIX)*np.exp(-np.log(1000)*time/rt60)
    tail[time < .024] = 0
    tail /= np.linalg.norm(tail)
    for ms, gain in zip((13, 24, 39, 78), (.85, -.60, .41, .28)):
        tail[round(ms*.001*vp.SR*rng.uniform(.8, 1.2))] += gain
    tail *= (1.25 if severe else .7)/np.linalg.norm(tail)
    tail[0] = 1.
    return tail


def scenario(block, name, seed):
    """One shared room and noise trace per five-way block, independent across blocks."""
    if name not in ("clean", *DEGRADED, STRESS):
        raise ValueError("Unknown condition")
    x = np.asarray(block, float)
    if x.ndim != 2 or x.shape[1] != PREFIX+LENGTH:
        raise ValueError("Expected a 2 s signal including preroll")
    if name in ("room", "room_pink6", STRESS):
        h = room_response(seed + (10000 if name == STRESS else 0), name == STRESS)
        size = 1 << (len(h)+x.shape[1]-2).bit_length()
        x = np.fft.irfft(np.fft.rfft(x, size)*np.fft.rfft(h, size), size)[:, :x.shape[1]]
    x = normalize(x[:, PREFIX:])
    if name in ("clean", "room"):
        return x
    db = {"white12": 12, "room_pink6": 6, STRESS: 0}[name]
    noise = np.random.default_rng(seed+1000+db).standard_normal(LENGTH)
    if name != "white12":
        curve = 1/np.sqrt(np.maximum(70., np.fft.rfftfreq(LENGTH, 1/vp.SR)))
        noise = np.fft.irfft(np.fft.rfft(noise)*curve)
    return normalize(x+normalize(noise)*10**(-db/20))


# Filter-bank powers span 100-5500 Hz at 20 ms resolution, as in vocal_phrase.
COSINE = np.cos(np.outer(np.arange(24)+.5, np.arange(1, 13))*np.pi/24)
BASELINES = ("energy", "spectrum", "mean_spectrum")
ORIGINAL = (*BASELINES, "cepstrum", "cepstrum_delta", "pcen", "rank", "floor")
# Exploratory extension after the first development pass. Keep both
# winners frozen and visible. The nuisance-only fit has no templates.
FEATURES = (*ORIGINAL, "broad_rank")
METHODS = FEATURES + tuple(f+"_contrast" for f in FEATURES)
ADAPT = ("spectrum", "pcen_contrast", "rank_contrast", "broad_rank_contrast")
# Pre-holdout diagnostic ablations of the two development winners. Same
# input frames, nine scan positions and contrast normalization. These
# are comparisons only and cannot change either method selection.
ORDERLESS = {"rank_contrast": "bag_rank_contrast",
             "adjusted_broad_rank_contrast": "adjusted_bag_broad_rank_contrast"}
EXTRA = tuple(name.removeprefix("adjusted_") for name in ORDERLESS.values())


def soft_rank(x):
    """Smooth temporal percentile position per channel. Silence is tied."""
    quantiles = np.quantile(x, [.1, .3, .5, .7, .9], axis=1)
    scale = np.maximum((quantiles[3]-quantiles[1])*.08, 1e-12)
    return sum(np.tanh((x-q[:, None, :])/scale[:, None, :]) for q in quantiles)


def nuisance_stats(power, mel):
    """Whole-clip summaries. No target text, word timing, labels or room ID."""
    level = np.log(power[:, :, 0]+1e-12)
    spread = np.quantile(level, .9, axis=1)-np.quantile(level, .1, axis=1)
    flatness = np.mean(np.log(mel+1e-12), axis=-1)-np.log(mel.mean(-1)+1e-12)
    magnitude = np.sqrt(mel+1e-12)
    u = magnitude/np.linalg.norm(magnitude, axis=-1, keepdims=True)
    similarity = np.sum(u[:, 1:]*u[:, :-1], axis=-1)
    return np.column_stack((spread, np.std(level, axis=1), flatness.mean(1),
                            flatness.std(1), similarity.mean(1)))


def windows(clips):
    """Feature alternatives for a matched number of scan positions."""
    x = clips.reshape(-1, FRAMES, vp.FRAME)
    power = np.mean(x*x, axis=-1, keepdims=True)
    mel = (np.abs(np.fft.rfft(x*np.hanning(vp.FRAME)))**2) @ vp.mel_filters().T

    def relative(a, axis):
        v = a[:, INDEX]
        db = np.log(np.maximum(v, np.maximum(1e-20, v.max((2, 3), keepdims=True)*1e-6)))
        return db-db.mean(axis=axis, keepdims=True)

    def center(v):
        z = v-v.mean(axis=2, keepdims=True)
        return z/np.maximum(np.sqrt(np.mean(z*z, axis=(2, 3), keepdims=True)), 1e-10)

    logmel = relative(mel, 3)
    yields = {"energy": relative(power, 2), "spectrum": logmel, "mean_spectrum": logmel}
    cep = center(logmel @ COSINE)
    pad = np.pad(cep, ((0, 0), (0, 0), (2, 2), (0, 0)), mode="edge")
    delta = (pad[:, :, 3:-1]-pad[:, :, 1:-3]+2*(pad[:, :, 4:]-pad[:, :, :-4]))/10
    yields["cepstrum"] = cep
    yields["cepstrum_delta"] = np.concatenate((cep, center(delta)), axis=3)

    # Per-channel energy normalization with 160 ms smoothing.
    state = mel[:, :5].mean(1)
    smooth = np.empty_like(mel)
    weight = 1-np.exp(-.02/.16)
    for j in range(FRAMES):
        state = (1-weight)*state+weight*mel[:, j]
        smooth[:, j] = state
    pcen = np.sqrt(2+mel/(smooth+1e-6)**.96)-np.sqrt(2)
    yields["pcen"] = center(pcen[:, INDEX])

    yields["rank"] = center(soft_rank(mel)[:, INDEX])
    broad = mel.reshape(len(mel), FRAMES, 8, 3).sum(-1)
    padded = np.pad(broad, ((0, 0), (1, 1), (0, 0)), mode="edge")
    smooth = (padded[:, :-2]+2*padded[:, 1:-1]+padded[:, 2:])/4
    yields["broad_rank"] = center(soft_rank(smooth)[:, INDEX])
    floor = np.maximum(np.quantile(mel, .1, axis=1)[:, None, :], 1e-9)
    adjusted = np.log1p(np.maximum(mel-floor, 0.)/floor)
    yields["floor"] = center(adjusted[:, INDEX] @ COSINE)
    yields["nuisance"] = nuisance_stats(power, mel)
    return yields


def unordered_distances(q, a):
    """Symmetric mean of nearest frame costs, invariant to frame permutation.

    Unlike DTW this also permits many-to-one matches, so any separation
    from this ablation alone cannot establish a unique role for order.
    """
    sq = ((q*q).sum(-1)[:, None, :, None]+(a*a).sum(-1)[None, :, None, :]
          - 2*q[:, None] @ a.transpose(0, 2, 1)[None])
    sq = np.maximum(0, sq)
    return .5*(sq.min(3).mean(2)+sq.min(2).mean(2))


def compare(probes, anchors):
    """Return a (phrase block, role, start) cost for every representation."""
    out = {}
    for name in (*FEATURES, *(key.removesuffix("_contrast") for key in EXTRA)):
        source = name.removeprefix("bag_")
        original = probes[source]
        q = original.reshape(-1, vp.WIDTH, original.shape[-1])
        a = anchors[source][:, 4]  # known onset at 400 ms
        if name == "mean_spectrum":
            d = ((q.mean(1)[:, None]-a.mean(1)[None])**2).sum(2)
        elif name.startswith("bag_"):
            d = unordered_distances(q, a)
        else:
            d = vp.distances(q, a)
        raw = np.median(d, axis=1).reshape(-1, len(ROLES), len(STARTS))
        if name in FEATURES:
            out[name] = raw
        # Contrast against the median distance of this same search, with
        # exactly equal opportunity for a match in each test sentence.
        out[name+"_contrast"] = raw / np.maximum(np.median(raw, axis=2, keepdims=True), 1e-12)
    return out


def scan(stage, pcm):
    conditions = ("clean", *DEGRADED) + ((STRESS,) if stage == "final" else ())
    nblocks = len(CARRIERS[stage])
    nfamilies = len(FAMILIES[stage])
    groups = pcm.reshape(nfamilies, -1, PREFIX+LENGTH)
    scores = {m: {c: [] for c in conditions} for m in (*METHODS, *EXTRA, "nuisance")}
    copy = []
    for i, group in enumerate(groups):
        x = np.asarray(group, float)/32768.
        anchors = windows(normalize(x[:3, PREFIX:]))
        k = PREFIX+4*vp.STEP*vp.FRAME
        refs = x[:3, k:k+vp.WIDTH*vp.FRAME]
        copy.append([max(max_corr(ref, y[PREFIX:]) for ref in refs) for y in x[3:]])
        blocks = x[3:].reshape(nblocks, len(ROLES), -1)
        for cond in conditions:
            base = SEED + (50000 if stage == "final" else 0) + i*100
            y = np.concatenate([scenario(block, cond, base+j) for j, block in enumerate(blocks)])
            features = windows(y)
            scores["nuisance"][cond].append(features["nuisance"].reshape(nblocks, len(ROLES), -1))
            for key, d in compare(features, anchors).items():
                scores[key][cond].append(d)
    return {m: {c: np.stack(v) for c, v in group.items()} for m, group in scores.items()}, copy


def fit_cutoff(minima):
    """Maximize balanced accuracy at <=10% negative acceptance. Lower cutoff wins ties."""
    x = np.asarray(minima)
    if x.ndim < 2 or x.shape[-1] != len(ROLES) or not x.size or not np.isfinite(x).all():
        raise ValueError("Expected finite five-way blocks")
    hit = np.sort(x[..., 0].ravel())
    false = np.sort(x[..., 1:].ravel())
    grid = np.r_[np.nextafter(x.min(), -np.inf), hit]
    tp = np.searchsorted(hit, grid, side="right")
    fp = np.searchsorted(false, grid, side="right")
    gain = tp*len(false)-fp*len(hit)
    return float(grid[np.argmax(np.where(fp <= FALSE_CAP*len(false), gain, -np.inf))])


def summary(minima, cutoff):
    """No pooling of overlapping starts as independent tests."""
    x = np.asarray(minima).reshape(-1, len(ROLES))
    n = len(x)
    accept = x <= cutoff
    margin = x[:, 1:]-x[:, :1]
    tp = int(accept[:, 0].sum())
    fp = int(accept[:, 1:].sum())
    return dict(blocks=n, hits=tp, false=fp, false_by_variant=accept[:, 1:].sum(0).tolist(),
                false_blocks=int(accept[:, 1:].any(1).sum()),
                balanced=.5*(tp/n+1-fp/(4*n)), top=int((margin > 1e-9).all(1).sum()),
                wins=(margin > 1e-9).sum(0).tolist(),
                ties=(abs(margin) <= 1e-9).sum(0).tolist())


def pooled(group):
    """Equal weighting for every phrase, carrier and degraded condition."""
    return np.concatenate([group[c].min(-1) for c in DEGRADED], axis=1)


def fit_ridge(stats, minima=None):
    """Fixed ridge penalty, with training-only centering and scaling.

    Model the expected lowest negative cost from clip summaries, separately
    for each candidate method. Without costs, fit a nuisance-only baseline.
    """
    if minima is None:
        target = np.ones(stats.shape[:-1])
        target[:, :, 0] = 0.
    else:
        stats = stats[:, :, 1:, :]
        target = minima[:, :, 1:]
    x = stats.reshape(-1, stats.shape[-1])
    y = target.ravel()
    scale = np.maximum(x.std(0), 1e-9)
    standardized = (x-x.mean(0))/scale
    ridge = len(y)*.1*np.eye(x.shape[1])
    beta = np.linalg.solve(standardized.T@standardized+ridge, standardized.T@(y-y.mean()))/scale
    return dict(intercept=float(y.mean()-x.mean(0)@beta), coefficients=beta.tolist())


def predict(stats, model):
    return stats@np.array(model["coefficients"])+model["intercept"]


def extend(scores, selection):
    """Apply frozen regressions to every clip without test labels or search hints."""
    stats = scores.pop("nuisance")
    for name, model in selection["models"].items():
        scores[name] = {}
        for c, x in stats.items():
            estimate = predict(x, model)[..., None]
            scores[name][c] = (estimate if name == "nuisance_only"
                               else scores[name.removeprefix("adjusted_")][c]-estimate)


def select(scores):
    results = {}
    models = {}
    stats = np.concatenate([scores["nuisance"][c] for c in DEGRADED], axis=1)
    n = len(stats)
    if n < 2:
        raise ValueError("Need at least two development families")
    candidates = (*METHODS, *("adjusted_"+m for m in ADAPT))
    for method in dict.fromkeys((*candidates, "nuisance_only", *EXTRA, *ORDERLESS.values())):
        nuisance = method == "nuisance_only"
        base = method.removeprefix("adjusted_")
        values = None if nuisance else pooled(scores[base])

        def adjust(train):
            if not nuisance and method == base:
                return values, None
            model = fit_ridge(stats[train], None if nuisance else values[train])
            predicted = predict(stats, model)
            return (predicted if nuisance else values-predicted), model

        folds = []
        for i in range(n):
            train = np.arange(n) != i
            corrected, _ = adjust(train)
            cut = fit_cutoff(corrected[train])
            folds.append(dict(cutoff=cut, **summary(corrected[i], cut)))
        corrected, model = adjust(slice(None))
        if model:
            models[method] = model
        results[method] = dict(cutoff=fit_cutoff(corrected), folds=folds,
                               cv_balanced=float(np.mean([s["balanced"] for s in folds])))
    def best(candidates):
        return max(candidates, key=lambda name: results[name]["cv_balanced"])
    original = best([m for m in METHODS if m.removesuffix("_contrast") in ORIGINAL])
    chosen = best(candidates)
    return dict(original=original, method=chosen, selection=results, models=models)


def sign_flip(differences):
    """Two-sided exact paired sensitivity check treating each phrase family as a unit."""
    d = np.asarray(differences, float)
    if d.ndim != 1 or not 1 <= len(d) <= 12 or not np.isfinite(d).all():
        raise ValueError("Need 1..12 finite family differences")
    bits = (np.arange(1 << len(d))[:, None] >> np.arange(len(d))) & 1
    stats = abs((2*bits-1) @ d)
    return float((stats >= abs(d.sum())-1e-12).mean())


def comparisons(reports, winners):
    """Auxiliary only. Shared TTS units and contexts challenge family exchangeability."""
    def values(name):
        return np.array([r["balanced"] for r in reports[name]["families"]])
    rows = {}
    for chosen in dict.fromkeys(winners):
        controls = (*BASELINES, ORDERLESS[chosen]) if chosen in ORDERLESS else BASELINES
        for name in controls:
            diff = values(chosen)-values(name)
            rows[chosen+" minus "+name] = dict(mean_advantage=float(diff.mean()), p=sign_flip(diff))
    highest = 0.
    for j, name in enumerate(sorted(rows, key=lambda k: rows[k]["p"])):
        highest = max(highest, (len(rows)-j)*rows[name]["p"])
        rows[name]["holm"] = min(1., highest)
    return rows


def describe(scores, selection, stage):
    reports = {}
    pos = np.array([j["step"] for j in jobs(stage)
                    if j["split"] == stage and j["variant"] == 0]).reshape(len(FAMILIES[stage]), -1)
    for name, group in scores.items():
        cutoff = selection["selection"][name]["cutoff"]
        noisy = pooled(group)
        report = dict(cutoff=cutoff, degraded=summary(noisy, cutoff),
                      families=[summary(v, cutoff) for v in noisy], conditions={})
        for cond, scans in group.items():
            minima = scans.min(-1)
            if name == "nuisance_only":
                report["conditions"][cond] = summary(minima, cutoff)
                continue
            near = np.abs(scans[:, :, 0].argmin(-1)-pos) <= 1
            oracle = np.take_along_axis(scans, pos[:, :, None, None], axis=-1).squeeze(-1)
            report["conditions"][cond] = dict(
                **summary(minima, cutoff), near_hits=int((near & (minima[:, :, 0] <= cutoff)).sum()),
                aligned_top=summary(oracle, cutoff)["top"])
        reports[name] = report
    return reports


def code_digest():
    here = Path(__file__).parent
    sources = ("vocal_phrase_bench.py", "vocal_phrase.py", "vocal_absence.py",
               "vocal_matched_phrase.py", "vocal_scan.py")
    return hashlib.sha256("".join((here/f).read_text(encoding="utf8")
                                   for f in sources).encode()).hexdigest()


def fingerprint(content):
    return hashlib.sha256(json.dumps(content, sort_keys=True, allow_nan=False).encode()).hexdigest()


def load_lock(lock, digest):
    selection = json.loads(lock.read_text(encoding="utf8"))
    signature = selection.pop("selection_sha256")
    if signature != fingerprint(selection):
        raise ValueError("Frozen development lock was modified.")
    if selection["source_sha256"] != digest:
        raise ValueError("Development code has changed. Review the frozen benchmark first.")
    selection["selection_sha256"] = signature
    return selection


def analyze(stage, generate=False, base=BASE):
    lock = base/"develop"/"selection.json"
    digest = code_digest()
    if stage == "final":
        selection = load_lock(lock, digest)
    folder = base/stage
    folder.mkdir(parents=True, exist_ok=True)
    if generate:
        if (folder/"render.npz").exists():
            raise FileExistsError("Keep saved fixtures. Run again without --render.")
        render(folder, stage)
    pcm, marks = read_session(folder, stage)
    fixture_digest = hashlib.sha256(pcm).hexdigest()
    scores, corr = scan(stage, pcm)
    if stage == "develop":
        selection = dict(source_sha256=digest, develop_pcm_sha256=fixture_digest, **select(scores))
        selection["selection_sha256"] = fingerprint(selection)
        if (base/"final"/"render.npz").exists():
            if not lock.exists() or selection != load_lock(lock, digest):
                raise ValueError("Selection drift after holdout access. Preserve the original result.")
        lock.write_text(json.dumps(selection, indent=2, allow_nan=False)+"\n", encoding="utf8")
    extend(scores, selection)
    reports = describe(scores, selection, stage)
    copy = np.array(corr)
    duration = (marks[:, 2]-marks[:, 0])/vp.SR
    result = dict(stage=stage, source_sha256=digest, fixture_sha256=fixture_digest,
                  selection_sha256=selection["selection_sha256"],
                  seed=SEED, anchor_voice=VOICE["anchor"], probe_voice=VOICE[stage],
                  families=FAMILIES[stage], roles=ROLES, utterances=len(marks),
                  phrase_span_s=[float(duration.min()), float(duration.max())],
                  phrase_longer_than_window=int((duration > vp.WIDTH*vp.FRAME/vp.SR).sum()),
                  max_template_r=float(copy.max()), copy_flags=np.argwhere(copy > COPY_LIMIT).tolist(),
                  original=selection["original"], selected=selection["method"], reports=reports,
                  comparisons=comparisons(reports, [selection["original"], selection["method"]])
                  if stage == "final" else {},
                  limitations="One synthetic speech engine. Phrases and speakers are held out jointly, "
                              "so separate template, voice and context effects are unresolved. "
                              "Templates use approximate synthesis onsets. Tests share waveforms. "
                              "Equal trial lengths and approximate locations are easier than field search.")
    np.savez_compressed(folder/"scans.npz", **{m+"_"+c: x for m, group in scores.items()
                                             for c, x in group.items()})
    (folder/"report.json").write_text(json.dumps(result, indent=2, allow_nan=False)+"\n", encoding="utf8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("develop", "final"))
    parser.add_argument("--render", action="store_true", help="Synthesize new offline fixtures once")
    args = parser.parse_args()
    result = analyze(args.stage, args.render)
    print(args.stage, result["selected"], "max absolute r", round(result["max_template_r"], 4))
    for k in dict.fromkeys((result["original"], result["selected"], *BASELINES, "nuisance_only")):
        print(k, result["reports"][k]["degraded"])
    print("Sign-flip sensitivity", result["comparisons"])
