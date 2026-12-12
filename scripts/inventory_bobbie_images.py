"""Inventory PDF image resource keys without extracting images or performing OCR.

Run using a Python environment with pypdf (the Codex bundled runtime includes it).
The source-text page JSON files are read solely for PDF paths and provenance;
they are never changed. Physical page numbers are one-based.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import pypdf


ROOT = Path(__file__).resolve().parents[1]
SOURCE_TEXT = ROOT / "data/analysis/bobbie-short-audit/source-text"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def json_key(key):
    """Preserve nested form-resource paths rather than flattening their names."""
    if isinstance(key, (list, tuple)):
        return [json_key(part) for part in key]
    return str(key)


def inventory(part: str) -> dict:
    page_path = SOURCE_TEXT / f"{part}-pages.json"
    page_file_hash = sha256(page_path)
    extracted = json.loads(page_path.read_text(encoding="utf-8-sig"))
    pdf_path = ROOT / extracted["source"]
    pdf_hash = sha256(pdf_path)
    if pdf_hash != extracted["sha256"]:
        raise ValueError(f"{part}: PDF hash differs from extracted-page provenance")
    reader = pypdf.PdfReader(pdf_path)
    if len(reader.pages) != extracted["page_count"]:
        raise ValueError(f"{part}: PDF and extracted-page counts differ")

    pages = []
    for number, page in enumerate(reader.pages, 1):
        # keys() lists resources. Never index page.images or access image.data.
        keys = [json_key(key) for key in page.images.keys()]
        pages.append({"physical_page": number, "image_count": len(keys),
                      "image_keys": keys})

    # Ensure neither PDF nor the shared page text changed during this read.
    if sha256(pdf_path) != pdf_hash or sha256(page_path) != page_file_hash:
        raise ValueError(f"{part}: an input changed during inventory")
    bearing = [page["physical_page"] for page in pages if page["image_count"]]
    return {
        "part": part,
        "source": extracted["source"],
        "pdf_sha256": pdf_hash,
        "page_text_source": page_path.relative_to(ROOT).as_posix(),
        "page_text_sha256": page_file_hash,
        "page_count": len(pages),
        "image_bearing_pages_count": len(bearing),
        "image_bearing_pages": bearing,
        "image_resource_references_count": sum(page["image_count"] for page in pages),
        "pages": pages,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=SOURCE_TEXT / "image-inventory.json")
    args = parser.parse_args()
    documents = [inventory(part) for part in ("part1", "part2")]
    result = {
        "version": 1,
        "method": "pypdf page.images.keys(); one-based physical pages; no image-file extraction or OCR",
        "pypdf_version": pypdf.__version__,
        "scope": "Image resource references visible to pypdf, including nested form keys. Resources may repeat across pages. Counts do not establish distinct photographs, clippings, incidents, or text omitted from extraction. Image contents were not reviewed by this inventory.",
        "page_count": sum(doc["page_count"] for doc in documents),
        "image_bearing_pages_count": sum(doc["image_bearing_pages_count"] for doc in documents),
        "image_resource_references_count": sum(doc["image_resource_references_count"] for doc in documents),
        "documents": documents,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({key: result[key] for key in (
        "page_count", "image_bearing_pages_count", "image_resource_references_count")}, indent=2))
    for doc in documents:
        print(f"{doc['part']}: {doc['image_bearing_pages_count']}/{doc['page_count']} pages; "
              f"{doc['image_resource_references_count']} image resource references")


if __name__ == "__main__":
    main()
