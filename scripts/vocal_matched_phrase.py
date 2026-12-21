"""Test for a two-word phrase in balanced synthetic carrier sentences.

Run python -B scripts/vocal_matched_phrase.py --render once on Windows
with System.Speech and Microsoft Zira Desktop. The default command uses
the saved WAVs. Same speaker, carrier, position, duration, number of search
windows and RMS within each five-way trial. Every sentence is rendered in
full. No field recordings, listener data, online speech or device playback.
"""
import argparse
import hashlib
import json
import os
import subprocess
import wave

import numpy as np

import vocal_phrase as vp
from vocal_absence import costs, max_corr, threshold

BASE = vp.OUT / "matched_phrase"
VOICE = "Microsoft Zira Desktop"
SEED = 250394
PHRASES = ("blue kite", "kite blue", "glue kite", "blue light", "glue light")
METHODS = ("spectrum", "mean_spectrum", "energy", "flat_spectrum")
# Each pair of halves surrounds an arbitrary spoken code. Use a distinct
# carrier for every gallery, calibration and evaluation item.
CARRIERS = (
    "For this round say {} during the call.",
    "Listen for the words {} at the station.",
    "My answer was {} this time.",
    "He repeated {} a little louder.",
    "The operator chose {} for the trial.",
    "Today we heard {} in the lobby.",
    "Could you send {} to the team?",
    "A student wrote {} across the board.",
    "The runner used {} near the finish.",
    "The secret phrase {} changed last night.",
    "This message reads {} in plain text.",
    "We should try {} on the next page.",
    "Read the label {} before you continue.",
    "The letter mentions {} after the address.",
    "They shouted {} from the crowd.",
    "You should mark {} with a pencil.",
    "The last line says {} in the middle.",
    "Everyone remembered {} after the game.",
    "We can call it {} for a while.",
    "Our new password is {} until the weekend.",
    "The visitor whispered {} from the hall.",
    "Please copy {} into the first box.",
    "A sign displayed {} at the corner.",
    "Look up the entry {} in your notes.",
    "My teammate suggested {} for the code.",
    "On this card circle {} in red.",
    "The host announced {} once again.",
    "Did the captain mean {} or something else?",
    "I was told to record {} after lunch.",
    "The next clue includes {} somewhere in it.",
    "Tom selected {} as his answer.",
    "The guide translated {} into French.",
    "When you hear {} look to the left.",
    "During the meeting she added {} to our list.",
)
# Fixed anchor and probe windows. The target onset falls exactly on a
# searchable window start. No detector has access to its position at test.
FRAMES = 2 * vp.WIDTH
STARTS = np.arange(0, FRAMES - vp.WIDTH + 1, vp.STEP)
INDEX = STARTS[:, None] + np.arange(vp.WIDTH)
LENGTH = FRAMES * vp.FRAME
LEVEL = .03


def design():
    """First five anchors, next five calibration, 24 blocks of five probes."""
    for i, pattern in enumerate(CARRIERS):
        if i < 5:
            split, rate, offset = "anchor", 0, 4
        elif i < 10:
            split, rate, offset = "calibration", i-7, 3 + (i-5) % 4
        else:
            split, rate, offset = "test", (-2, 0, 2)[(i-10) % 3], 3 + (i-10) % 4
        prefix = pattern.index("{}")
        for j, phrase in enumerate(PHRASES if split == "test" else PHRASES[:1]):
            yield dict(id=f"{i:02d}_{j}", split=split, carrier=i, rate=rate,
                       offset=offset, phrase=phrase, text=pattern.format(phrase),
                       start=prefix, second=prefix+phrase.index(" ")+1,
                       after=prefix+len(phrase)+1)


SYNTH = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$base = $env:MATCHED_PHRASE
$jobs = Get-Content -LiteralPath (Join-Path $base 'design.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$s = [System.Speech.Synthesis.SpeechSynthesizer]::new()
$fmt = [System.Speech.AudioFormat.SpeechAudioFormatInfo]::new(
    16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,
    [System.Speech.AudioFormat.AudioChannel]::Mono)
$s.SetOutputToNull()
Register-ObjectEvent -InputObject $s -EventName SpeakProgress -SourceIdentifier words
try {
    $s.SelectVoice($env:MATCHED_VOICE)
    if ($s.Voice.Name -ne $env:MATCHED_VOICE) { throw 'Unexpected voice' }
    foreach ($job in $jobs) {
        $s.Rate = $job.rate
        $s.SetOutputToWaveFile((Join-Path $base ($job.id+'.wav')), $fmt)
        $s.Speak($job.text)
        $s.SetOutputToNull()
        $events = @(Get-Event -SourceIdentifier words)
        $times = @{}
        foreach ($e in $events) {
            $a = $e.SourceEventArgs
            $times[[int]$a.CharacterPosition] = [int][Math]::Round($a.AudioPosition.TotalSeconds*16000)
        }
        $events | Remove-Event
        $t = @($times[[int]$job.start], $times[[int]$job.second], $times[[int]$job.after])
        if ($t -contains $null) { throw ('Missing progress event for '+$job.id) }
        Write-Output ($job.id + ' ' + ($t -join ' '))
    }
} finally {
    Unregister-Event -SourceIdentifier words
    $s.Dispose()
}
"""


def render(folder):
    folder.mkdir(exist_ok=True, parents=True)
    (folder/"design.json").write_text(json.dumps(list(design()), indent=2), encoding="utf8")
    timing = subprocess.check_output(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", SYNTH],
        env=dict(os.environ, MATCHED_PHRASE=str(folder.resolve()), MATCHED_VOICE=VOICE), text=True)
    marks = {}
    for line in timing.splitlines():
        key, *times = line.split()
        marks[key] = list(map(int, times))
    (folder/"marks.json").write_text(json.dumps(dict(voice=VOICE, positions=marks),
                                              indent=2), encoding="utf8")


def extract(path, positions, offset):
    """Word times are synthesis events, not hand-aligned word annotations."""
    with wave.open(str(path)) as f:
        if (f.getnchannels(), f.getsampwidth(), f.getframerate()) != (1, 2, vp.SR):
            raise ValueError(f"Wrong audio format in {path}")
        y = np.frombuffer(f.readframes(f.getnframes()), dtype="<i2").astype(float) / 32768
    a, b, c = positions
    start = a - offset*vp.STEP*vp.FRAME
    stop = start+LENGTH
    if not 0 <= start <= a < b < c <= stop <= len(y):
        raise ValueError(f"Missing context or bad word positions in {path}")
    return y[start:stop]


def normalize(y):
    rms = np.sqrt(np.mean(y*y, axis=-1, keepdims=True))
    if not np.isfinite(rms).all() or np.any(rms <= 0):
        raise ValueError("Need finite nonzero power")
    return y*(LEVEL/rms)


def represent(y, noisy, seed):
    """Same log-mel and energy as vocal_phrase with no onset-dependent crop."""
    if y.shape != (LENGTH,):
        raise ValueError("Expected a 1.6 s clip")
    x = normalize(y)
    noise = normalize(np.random.default_rng(seed).standard_normal(len(x)))
    if noisy:
        x = normalize(x + 10**(-12/20)*noise)
    frames = x.reshape(FRAMES, vp.FRAME)

    def spectral(z):
        fft = abs(np.fft.rfft(z * np.hanning(vp.FRAME)))**2
        mel = (fft @ vp.mel_filters().T)[INDEX]
        db = np.log(np.maximum(mel, np.maximum(1e-20, mel.max((1, 2), keepdims=True)*1e-6)))
        return db - db.mean(axis=2, keepdims=True)

    # Tiny dither avoids undefined gain on digitally silent frames.
    flat = normalize(frames + 1e-5*noise.reshape(frames.shape))
    level = (frames**2).mean(axis=1)[INDEX, None]
    log = np.log(np.maximum(level, np.maximum(1e-20, level.max((1, 2), keepdims=True)*1e-6)))
    return dict(spectrum=spectral(frames), energy=log-log.mean(1, keepdims=True),
                flat_spectrum=spectral(flat))


def distance(windows, anchors, method):
    if method == "flat_spectrum":
        d = vp.distances(windows[method], anchors[method])
    else:
        d = costs(windows, anchors, method)
    return np.median(d, axis=1)


def summarize(scores, cutoff, positions):
    """A page can match at any single window. Trials within a block are paired."""
    if scores.shape[1:] != (len(PHRASES), len(STARTS)) or not np.isfinite(scores).all():
        raise ValueError("Expected finite block x phrase x scan costs")
    best = scores.min(2)
    win = scores.argmin(2)
    hits = best <= cutoff
    margins = best[:, 1:] - best[:, :1]
    located = hits[:, 0] & (np.abs(win[:, 0] - np.asarray(positions)) <= 1)
    return dict(blocks=len(best), target_hits=int(hits[:, 0].sum()),
                near_onset_hits=int(located.sum()), negative_hits=hits[:, 1:].sum(0).tolist(),
                paired_wins=(margins > 1e-9).sum(0).tolist(),
                paired_ties=(np.abs(margins) <= 1e-9).sum(0).tolist(),
                beats_all=int((margins > 1e-9).all(1).sum()))


def run(folder=BASE):
    jobs = list(design())
    marks = json.loads((folder/"marks.json").read_text(encoding="utf8"))
    if marks["voice"] != VOICE or json.loads((folder/"design.json").read_text(encoding="utf8")) != jobs:
        raise ValueError("Voice or fixture manifest mismatch")
    clips, digests, durations = [], {}, []
    for job in jobs:
        key = job["id"]
        path = folder/(key+".wav")
        times = marks["positions"][key]
        durations.append((times[2]-times[0])/vp.SR)
        clips.append(extract(path, times, job["offset"]))
        digests[key] = hashlib.sha256(path.read_bytes()).hexdigest()
    if len(set(digests.values())) != len(jobs):
        raise ValueError("Repeated file")
    # Check unmodified templates against probes, including calibration templates.
    templates = [y[job["offset"]*vp.STEP*vp.FRAME:][:vp.FRAME*vp.WIDTH]
                 for job, y in zip(jobs[:10], clips[:10])]
    copy = [max(max_corr(ref, y) for ref in templates) for y in clips[10:]]
    flags = [jobs[i+10]["id"] for i, corr in enumerate(copy) if corr > .95]
    results = dict(voice=VOICE, sha256=digests, seed=SEED, phrases=PHRASES,
                   span_s=[min(durations), max(durations)], max_r=max(copy), copy_flags=flags,
                   copy_corr=copy, starts_s=(STARTS*vp.FRAME/vp.SR).tolist(),
                   caution="Synthetic single voice with shared synthesis units and known approximate "
                           "locations. Comparisons share templates. Never pool as independent field data.")
    clean = [represent(y, False, SEED+i) for i, y in enumerate(clips)]
    anchors = {k: np.stack([data[k][job["offset"]] for job, data in zip(jobs[:5], clean[:5])])
               for k in clean[0]}
    probe_jobs = jobs[10::len(PHRASES)]
    positions = np.array([j["offset"] for j in probe_jobs])
    rates = np.array([j["rate"] for j in probe_jobs])
    results["methods"] = {}
    for name in METHODS:
        calibration = [float(distance(data, anchors, name).min()) for data in clean[5:10]]
        results["methods"][name] = dict(calibration=calibration, threshold=threshold(calibration))
    for condition in ["clean", "snr12"]:
        probes = (clean[10:] if condition == "clean" else
                  [represent(y, True, SEED+i) for i, y in enumerate(clips[10:], 10)])
        for name, method in results["methods"].items():
            costs_by_probe = np.stack([distance(p, anchors, name) for p in probes])
            scans = costs_by_probe.reshape(len(positions), len(PHRASES), len(STARTS))
            limit = method["threshold"]
            method[condition] = dict(**summarize(scans, limit, positions),
                                     by_rate={str(r): summarize(scans[rates==r], limit, positions[rates==r])
                                              for r in (-2, 0, 2)},
                                     minima=scans.min(2).tolist(), winners=scans.argmin(2).tolist())
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--render", action="store_true", help="Render one offline session with Windows System.Speech")
    args = parser.parse_args()
    if args.render:
        render(BASE)
    result = run()
    (BASE/"matched.json").write_text(json.dumps(result, indent=2, allow_nan=False)+"\n", encoding="utf8")
    print("Copy screen:", result["max_r"], result["copy_flags"], "Spans", result["span_s"])
    for name, method in result["methods"].items():
        for condition in ("clean", "snr12"):
            print(name, condition, {k:v for k,v in method[condition].items()
                                    if k not in ("by_rate", "minima", "winners")})
