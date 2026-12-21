"""Build a private, offline, source-masked listening session from windows.csv.

Run python scripts/vocal_review.py from the repo root. Open the generated
index.html locally. It embeds audio, so do not publish or commit it. Export
judgments before matching trial IDs to the separate session-specific key.
Requires NumPy and ffmpeg. All timestamps in the listener are clip-relative.
"""
import argparse
import base64
import csv
import hashlib
import io
import json
import random
import struct
import subprocess
import wave
import zlib
from collections import defaultdict
from pathlib import Path

import numpy as np

RATE = 16000
WORK = Path("data/analysis/vocal")


def select(rows, seed, limit, repeats):
    """Random order, sampling round-robin across roles if capped."""
    if not rows or limit < 1 or repeats < 0:
        raise ValueError("Need windows, a positive limit and nonnegative repeats")
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Each window needs a unique ID")
    rng = random.Random(seed)
    groups = defaultdict(list)
    for row in rng.sample(rows, len(rows)):
        groups[row["role"]].append(row)
    chosen = []
    while groups and len(chosen) < limit:
        for group in list(groups):
            chosen.append(groups[group].pop())
            if not groups[group]:
                del groups[group]
            if len(chosen) == limit:
                break
    rng.shuffle(chosen)
    # Reinsert a small subset at least a third of the session away.
    n = len(chosen)
    for row in rng.sample(chosen, min(repeats, n)):
        i = chosen.index(row)
        places = [j for j in range(len(chosen) + 1) if abs(j-i) >= n//3 and j not in (i, i+1)]
        if places:
            chosen.insert(rng.choice(places), row)
    return chosen


def spectrogram(pcm):
    """Indexed PNG with a fixed -80 to -15 dBFS scale and 32 ms Hann windows."""
    x = np.frombuffer(pcm, "<i2").astype(float) / 32768
    w = np.hanning(512)
    views = np.lib.stride_tricks.sliding_window_view(np.pad(x, 256), 512)
    frames = views[np.linspace(0, len(x), min(1400, 1 + len(x)//80), dtype=int)]
    a = np.abs(np.fft.rfft(frames * w)) * (2 / w.sum())
    a[:, [0, -1]] *= 0.5
    db = 20 * np.log10(np.maximum(1e-6, a))
    pixels = np.clip((db.T[::-1] + 80) * (255 / 65), 0, 255).astype("u1")
    anchors = [[12, 27, 36], [23, 71, 86], [47, 157, 158], [217, 214, 116], [255, 246, 219]]
    palette = np.array([np.interp(np.linspace(0, 4, 256), range(5), c)
                        for c in zip(*anchors)], "u1").T

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    header = struct.pack(">IIBBBBB", pixels.shape[1], pixels.shape[0], 8, 3, 0, 0, 0)
    scan = np.pad(pixels, ((0, 0), (1, 0))).tobytes()
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"PLTE", palette.tobytes())
            + chunk(b"IDAT", zlib.compress(scan)) + chunk(b"IEND", b""))


def media(rows, root):
    # Decode from the start once per file to avoid MP3 seek and encoder-delay drift.
    groups = defaultdict(dict)
    for row in rows:
        path = (root / row["path"]).resolve()
        if not path.is_relative_to(root.resolve()) or path.name.startswith("10 911 Call"):
            raise ValueError("Ineligible review source")
        channel = int(row.get("channel", 0))
        if not 0 <= channel < 64:
            raise ValueError("Invalid review channel index")
        if not path.is_file():
            raise ValueError("Review source missing")
        groups[path, channel][row["id"]] = row
    clips = {}
    for (path, channel), group in groups.items():
        data = subprocess.check_output([
            "ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", str(path),
            "-map", "0:a:0", "-af", f"pan=mono|c0=c{channel}", "-ar", str(RATE), "-f", "s16le", "-"
        ])
        for uid, row in group.items():
            a, b = [round(float(row[k]) * RATE) for k in ("start_s", "end_s")]
            if a < 0 or a >= len(data)//2 or b <= a or b > len(data)//2 + RATE//100:
                raise ValueError(f"Invalid time range for {uid}")
            pcm = data[2*a:2*b]
            buf = io.BytesIO()
            with wave.open(buf, "wb") as f:
                f.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
                f.writeframes(pcm)
            clips[uid] = {"seconds": len(pcm) / (2*RATE),
                          "sound": base64.b64encode(buf.getvalue()).decode(),
                          "plot": base64.b64encode(spectrogram(pcm)).decode()}
    return [clips[r["id"]] for r in rows]


def build(rows, root, output, seed=37, limit=48, repeats=2):
    order = select(rows, seed, limit, repeats)
    payload = json.dumps(media(order, root), separators=(",", ":"))
    digest = hashlib.sha256(payload.encode())
    digest.update(json.dumps(order, sort_keys=True).encode())
    session = digest.hexdigest()[:12]
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    output.mkdir(parents=True, exist_ok=True)
    key = output / f"key-{session}.csv"
    with key.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["session", "trial", "repeat_of", *rows[0]])
        writer.writeheader()
        first = {}
        for i, row in enumerate(order, 1):
            writer.writerow(dict(row, session=session, trial=i, repeat_of=first.get(row["id"], "")))
            first.setdefault(row["id"], i)
    page = output / "index.html"
    page.write_text(template.replace("__SESSION__", session).replace("__CLIPS__", payload), encoding="utf-8")
    return page, key, len(order)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--windows", type=Path, default=WORK / "windows.csv")
    parser.add_argument("--root", type=Path, default=Path("data/references"))
    parser.add_argument("--output", type=Path, default=WORK / "review")
    parser.add_argument("--seed", type=int, default=37)
    parser.add_argument("--limit", type=int, default=48, help="Maximum windows before repeat trials")
    parser.add_argument("--repeats", type=int, default=2)
    args = parser.parse_args()
    with args.windows.open(encoding="utf-8-sig", newline="") as f:
        windows = list(csv.DictReader(f))
    page, key, n = build(windows, args.root, args.output, args.seed, args.limit, args.repeats)
    print(f"{n} trials in {page}\nKeep this key separate until labels are locked: {key}")
