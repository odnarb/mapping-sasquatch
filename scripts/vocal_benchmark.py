"""Challenge the short-window matcher with known synthetic sentences.

From the checkout root: python scripts/vocal_benchmark.py --render
On Windows --render writes local offline System.Speech fixtures, never plays them.
Re-run without --render to use an existing fixture directory on any platform.
No Sierra excerpts or listener responses are read or changed.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

import numpy as np

from vocal_patterns import descriptors, high_only
from vocal_scan import OUT, SR, decode, measure, stats

BASE = OUT / "controls" / "speech"
SEED = 930172
SNR = 12
SENTENCES = (
    "Three red kites sailed high above a quiet village.",
    "Fold the silver paper gently along both edges.",
    "A narrow footbridge led past two abandoned cottages.",
    "Fresh coffee filled the kitchen just before sunrise.",
    "Six blue marbles rolled beneath my wooden desk.",
    "Please carry these heavy boxes down the stairs.",
    "Cold rain turned dusty roads into muddy rivers.",
    "Her old bicycle needs a brighter light for winter.",
    "Seven curious puppies chased leaves across the garden.",
    "Our youngest cousin collects colorful stamps from Spain.",
    "An empty bottle floated slowly toward the harbor.",
    "Grandpa repaired a broken chair with yellow glue.",
    "Warm bread tastes better with honey and butter.",
    "Somewhere behind those hills a distant train whistled.",
    "Nobody remembered which drawer held the spare keys.",
    "Small waves washed away every footprint on shore.",
    "The museum displays ancient pottery and bronze coins.",
    "We borrowed four lanterns for our camping trip.",
    "Bright stars appeared between clouds after midnight.",
    "Tell your brother his favorite team won again.",
    "Five tiny sparrows rested beside an open window.",
    "Every Saturday morning I practice scales on piano.",
    "My neighbor grows enormous pumpkins near her garage.",
    "Clean towels were stacked neatly inside that basket.",
    "Before heading home she bought a dozen oranges.",
    "Several pink balloons escaped during yesterday's picnic.",
    "Those children painted purple fish on smooth stones.",
    "Heavy snow delayed flights until early Wednesday afternoon.",
    "Write each number clearly below its matching picture.",
    "One gentle push sent our little boat downstream.",
    "At noon the market sells fragrant herbs and flowers.",
    "Remember to close all gates when leaving this pasture.",
)

# Read text as data. Never send it to an online service or the audio device.
SYNTH = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$base = $env:VOCAL_FIXTURES
$lines = Get-Content -LiteralPath (Join-Path $base 'phrases.txt') -Encoding UTF8
$s = [System.Speech.Synthesis.SpeechSynthesizer]::new()
try {
    $s.SetOutputToNull()
    Write-Output $s.Voice.Name
    foreach ($rate in 0, 3) {
        $s.Rate = $rate
        for ($i = 0; $i -lt $lines.Count; $i++) {
            $dest = Join-Path $base ('rate{0}-{1:D2}.wav' -f $rate,$i)
            $s.SetOutputToWaveFile($dest)
            $s.Speak($lines[$i])
            $s.SetOutputToNull()
        }
    }
} finally {
    $s.Dispose()
}
"""


def render(folder):
    folder.mkdir(exist_ok=True, parents=True)
    (folder/"phrases.txt").write_text("\n".join(SENTENCES), encoding="utf8")
    voice = subprocess.check_output(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", SYNTH],
        env=dict(os.environ, VOCAL_FIXTURES=str(folder.resolve())), text=True).strip()
    (folder/"voice.txt").write_text(voice, encoding="utf8")


def noisy_codec(y, rng):
    """Add independent white noise at fixed whole-utterance SNR, then MP3 round-trip."""
    z = rng.standard_normal(len(y))
    z *= np.sqrt(np.mean(y**2)/np.mean(z**2)) * 10**(-SNR/20)
    x = y + z
    x = x * (.85 / max(.85, np.max(abs(x))))
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-xerror"]
    mp3 = subprocess.check_output(cmd + ["-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-",
                                   "-codec:a", "libmp3lame", "-b:a", "64k", "-f", "mp3", "-"],
                                   input=x.astype("<f4").tobytes())
    raw = subprocess.check_output(cmd + ["-f", "mp3", "-i", "-", "-f", "f32le", "-"],
                                  input=mp3)
    # MP3 pipes can include encoder delay. Keep it as a challenge for window alignment.
    return np.frombuffer(raw, dtype="<f4")


def windows_score(a, b):
    if not len(a) or not len(b):
        return -2.
    return float((a.reshape(len(a), -1) @ b.reshape(len(b), -1).T).max())


def sequence(y, level_only=False):
    """Summarize 32 equal time slices. No annotations or target phrase text used."""
    # Trim endpoints by relative energy, leaving internal pauses intact.
    n = SR // 100
    a = y[:len(y)//n*n].reshape(-1, n)
    energy = np.mean(a**2, axis=1)
    if not len(energy):
        raise ValueError("No usable speech envelope")
    selected = np.flatnonzero(energy > max(energy.max() * .16, 1e-10))
    if len(selected) < 2:
        raise ValueError("No usable speech envelope")
    y = a[selected[0]:selected[-1]+1].ravel()
    if len(y) < SR // 2:
        raise ValueError("Need a longer utterance")
    # Short spectra are computed at original pitch, then pooled over relative time.
    size = SR // 40
    fr = np.lib.stride_tricks.sliding_window_view(y, size)[::n]
    spec = abs(np.fft.rfft(fr * np.hanning(size)))**2
    bands = np.unique(np.round(np.geomspace(3, 126, 19)).astype(int))
    spec = np.stack([spec[:, i:j].mean(axis=1) for i,j in zip(bands, bands[1:])], axis=1)
    chunks = np.array_split(spec, 32)
    if len(chunks[-1]) == 0:
        raise ValueError("Need a longer utterance")
    x = np.stack([c.mean(axis=0) for c in chunks])
    if level_only:
        x = x.sum(axis=1, keepdims=True)
    # Use the same floor for both quiet clean segments and noisy probes.
    x = np.log(x + x.max() * .0005 + 1e-12)
    x -= x.mean(axis=0, keepdims=True)
    return x.ravel() / max(1e-10, np.linalg.norm(x))


def evaluate(scores):
    """Rows are probes, columns are gallery entries. Missing and tied rows cannot win."""
    if scores.ndim != 2 or scores.shape[0] != scores.shape[1] or len(scores) < 2:
        raise ValueError("Expected square paired score matrix")
    true = scores.diagonal()
    other = np.where(np.eye(len(scores), dtype=bool), -2., scores).max(axis=1)
    hit = (true > other + 1e-6) & (true > -2.)
    good = (true > -2.) & (other > -2.)
    return dict(n=len(scores), top1=int(hit.sum()), missing=int((~good).sum()),
                median_true=round(float(np.median(true[good])), 4) if good.any() else None,
                median_best_wrong=round(float(np.median(other[good])), 4) if good.any() else None,
                rows=[[None if v == -2 else round(float(v), 5) for v in row] for row in scores])


def benchmark(folder):
    if (folder/"phrases.txt").read_text(encoding="utf8").splitlines() != list(SENTENCES):
        raise ValueError("Regenerate matching fixtures with --render")
    rng = np.random.default_rng(SEED)
    names = [[folder/f"rate{r}-{i:02d}.wav" for i in range(len(SENTENCES))] for r in (0, 3)]
    slow, fast = [[decode(p) for p in group] for group in names]
    report = dict(voice=(folder/"voice.txt").read_text(encoding="utf8").strip(), seed=SEED,
                  snr_db=SNR, wav_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest()
                                         for group in names for p in group},
                  median_duration_ratio=round(float(np.median([len(f)/len(s)
                                                               for s,f in zip(slow,fast)])), 4),
                  control_octaves=stats(np.vstack([measure(y) for y in slow]))["stack_pct"])
    print(report["voice"], report["median_duration_ratio"], report["control_octaves"], flush=True)
    probes = {"copy_codec_noise":[noisy_codec(x, rng) for x in slow],
              "faster_clean":fast, "faster_codec_noise":[noisy_codec(x, rng) for x in fast]}
    references = [descriptors(y)[1] for y in slow]
    whole = np.stack([sequence(y) for y in slow])
    levels = np.stack([sequence(y, True) for y in slow])
    for label, ys in probes.items():
        probe = [descriptors(y)[1] for y in ys]
        result = {}
        for method, transform in [("window", lambda x:x), ("window_high", high_only)]:
            gallery = [transform(x) for x in references]
            group = [transform(x) for x in probe]
            scores = np.array([[windows_score(a, b) for b in gallery] for a in group])
            result[method] = evaluate(scores)
        result["whole"] = evaluate(np.stack([sequence(y) for y in ys]) @ whole.T)
        result["power_only"] = evaluate(np.stack([sequence(y, True) for y in ys]) @ levels.T)
        report[label] = result
        print(label, {k:(v["top1"],v["missing"],v["median_true"],v["median_best_wrong"])
                      for k,v in result.items()}, flush=True)
    (folder/"scores.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--render", action="store_true", help="Create offline synthetic controls on Windows")
    args = parser.parse_args()
    if args.render:
        render(BASE)
    benchmark(BASE)
