"""Create stable paragraph units for a reviewed Bobbie Short account rebuild."""
from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
import re

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/analysis/bobbie-short-rebuild"


def main():
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    OUT.mkdir(parents=True, exist_ok=True)
    units, documents = [], []
    image_inventory = json.loads((ROOT / "data/analysis/bobbie-short-audit/source-text/image-inventory.json").read_text(encoding="utf-8"))
    for number in (1, 2):
        relative = f"data/references/The-de-facto-Sasquatch-Behaviors-PART-{number}.pdf"
        path = ROOT / relative
        reader = PdfReader(path)
        images = next(d for d in image_inventory["documents"] if d["part"] == f"part{number}")
        pdf_hash = hashlib.sha256(path.read_bytes()).hexdigest()
        if pdf_hash != images["pdf_sha256"]:
            raise ValueError("Source changed after image inventory")
        document_units = []
        for page_number, page in enumerate(reader.pages, 1):
            layout = page.extract_text(extraction_mode="layout") or ""
            blocks = [block.strip() for block in re.split(r"\n\s*\n", layout) if block.strip()]
            # A printed folio at a page margin is not a source paragraph.
            if blocks and blocks[0].strip() == str(page_number):
                blocks.pop(0)
            if blocks and blocks[-1].strip() == str(page_number):
                blocks.pop()
            for block_number, block in enumerate(blocks, 1):
                text = re.sub(r"(?<=\w)-\s*\n\s*(?=\w)", "", block)
                text = re.sub(r"\s+", " ", text).strip()
                document_units.append({"id": f"p{number}-{page_number:04d}-{block_number:03d}",
                                       "part": f"part{number}", "page": page_number,
                                       "block": block_number, "kind": "text", "text": text})
            image_page = images["pages"][page_number - 1]
            for image_number, key in enumerate(image_page["image_keys"], 1):
                document_units.append({"id": f"p{number}-{page_number:04d}-img{image_number:02d}",
                                       "part": f"part{number}", "page": page_number,
                                       "kind": "image", "image_key": key, "text": None})
        units.extend(document_units)
        documents.append({"part": f"part{number}", "path": relative, "sha256": pdf_hash,
                          "pages": len(reader.pages), "unit_count": len(document_units)})
        print(json.dumps(documents[-1]), flush=True)
    source = {"version": 1, "method": "pypdf layout text, blank-line paragraph units; margin folios removed; image units appended to owning page", "documents": documents, "units": units}
    (OUT / "source-units.json").write_text(json.dumps(source, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for name, selection in (
        ("part1", [u for u in units if u["part"] == "part1"]),
        ("part2a", [u for u in units if u["part"] == "part2" and u["page"] <= 198]),
        ("part2b", [u for u in units if u["part"] == "part2" and u["page"] >= 199]),
    ):
        (OUT / f"{name}-units.json").write_text(json.dumps(selection, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (OUT / f"{name}-units.txt").write_text("\n\n".join(f"[{u['id']}] {u['text'] if u['kind']=='text' else '[IMAGE RESOURCE '+str(u['image_key'])+']'}" for u in selection), encoding="utf-8")


if __name__ == "__main__":
    main()
