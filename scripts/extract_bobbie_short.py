"""Extract both locally acquired Bobbie Short PDFs with physical page provenance."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data/analysis/bobbie-short-audit/source-text"


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for part in (1, 2):
        source = ROOT / f"data/references/The-de-facto-Sasquatch-Behaviors-PART-{part}.pdf"
        reader = PdfReader(source)
        pages = [
            {"physical_page": index + 1, "text": page.extract_text() or ""}
            for index, page in enumerate(reader.pages)
        ]
        result = {
            "source": source.relative_to(ROOT).as_posix(),
            "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            "page_count": len(pages),
            "method": "pypdf text extraction; physical pages are one-based",
            "pages": pages,
        }
        (OUTPUT / f"part{part}-pages.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        (OUTPUT / f"part{part}-text.txt").write_text(
            "\n\f\n".join(f"PHYSICAL PAGE {page['physical_page']}\n{page['text']}" for page in pages),
            encoding="utf-8",
        )
        print(json.dumps({"part": part, "pages": len(pages), "characters": sum(len(p['text']) for p in pages)}), flush=True)


if __name__ == "__main__":
    main()
