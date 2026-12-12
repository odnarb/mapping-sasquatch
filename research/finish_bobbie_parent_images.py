"""Parent inspection of isolated page206 image resources, after shard review."""
import json
from pathlib import Path

path = Path(__file__).resolve().parent / "bobbie-rebuild-part2b.json"
review = json.loads(path.read_text(encoding="utf-8"))
for image in review["images"]:
    if image["unit"] == "p2-0206-img01":
        image.update(description="Photograph of Don Monroe beside a small track cast. Parent isolated and visually inspected the full /Image459 resource, resolving the overlap in the page rendering.",
                     account_key="iddins-davis-tracks",
                     transcription="Ken Iddins-M.K. Davis and Don Monroe trip into Bluff Creek Drainage June, 2012. Baby track")
    if image["unit"] == "p2-0206-img02":
        image.update(description="Photograph and enlarged inset of an alleged partial hand beneath vegetation. Parent isolated and visually inspected the full /Image460 resource, resolving the overlap in the page rendering. No additional legible text.",
                     account_key="davis-juvenile-hand")
review["review_method"] = review["review_method"].replace("Page 206 illustrations overlap, so obscured portions were not visible.",
    "Page 206 illustrations overlap in the page rendering; parent subsequently extracted and visually inspected both complete embedded resources and linked each to its account, transcribing the cast-photo caption.")
path.write_text(json.dumps(review, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
print("Updated and linked both page206 image resources")
