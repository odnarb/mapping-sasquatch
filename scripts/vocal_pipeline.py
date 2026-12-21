"""Run the private audio workflow from the repository root.

Needs Python 3.10+, NumPy, FFmpeg and ffprobe on PATH. Put the Sierra volumes
in data/references/BigfootRecordings_Vol1 and BigfootRecordings_Vol2.
Optional separate field captures belong under data/references/field/.
Example: python scripts/vocal_pipeline.py --extra field/session/clip.wav
Keep outputs and raw recordings in the ignored local data directory.
"""
import argparse
from pathlib import Path
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extra", action="append", default=[], type=Path,
                        help="Field file relative to data/references. Repeat per file.")
    args = parser.parse_args()
    extra = [x for p in args.extra for x in ("--extra", p.as_posix())]
    for script, flags in [
        ("scan", extra), ("overlap", extra), ("patterns", []),
        ("review", ["--windows", "data/analysis/vocal/listening.csv"])
    ]:
        subprocess.run([sys.executable, "-B", "scripts/vocal_" + script + ".py", *flags], check=True)


if __name__ == "__main__":
    main()
