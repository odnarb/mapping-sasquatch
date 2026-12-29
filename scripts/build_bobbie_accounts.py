"""Build the Bobbie Short account catalog from reviewed, source-anchored annotations.

Offline and deterministic apart from the recorded local build time. Never changes
the legacy catalog or PDFs. Source coverage is a conservation check, not a proof
of sighting completeness or witness accuracy.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timezone, date
import hashlib
import json
from pathlib import Path
import re

from bobbie_readable_text import ReadableText

ROOT = Path(__file__).resolve().parents[1]
BASE = "data/analysis/bobbie-short-rebuild"
OUTPUT = "data/Bobbie-Short-accounts-reviewed.json"
LEGACY = "data/Bobbie-Short-sightings-catalog.json"
SHARDS = ("part1", "part2a", "part2b")
ACCOUNT_TYPES = {"first_person", "secondhand", "historical", "traditional",
                 "evidence_only", "author_experience", "disputed_example", "fictional_example", "unspecified"}
SCOPE_TYPES = {"single", "multiple", "uncertain"}
CONTEXT_TYPES = {"editorial", "general_discussion", "reference", "heading", "illustration", "other"}
RELATIONSHIPS = {"same_account_retelling", "possibly_related", "continuation", "overlapping_account_series"}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(root, path):
    return json.loads((root / path).read_text(encoding="utf-8-sig"))


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def normalized(text):
    return " ".join(re.findall(r"\w+", text.casefold()))


def grams(text, n=5):
    words = normalized(text).split()
    return {tuple(words[i:i+n]) for i in range(max(0, len(words)-n+1))}


def expand_span(span, units, order):
    """Return (unit id, start char, end char); images use [0, 1)."""
    start, end = span["start"], span.get("end", span["start"])
    if start not in order or end not in order:
        raise ValueError(f"Unknown span endpoint: {span}")
    first, last = order[start], order[end]
    if first > last or units[first]["part"] != units[last]["part"]:
        raise ValueError(f"Reversed or cross-document span: {span}")
    result = []
    for index in range(first, last+1):
        unit = units[index]
        length = len(unit["text"]) if unit["kind"] == "text" else 1
        a = span.get("start_char", 0) if index == first else 0
        b = span.get("end_char", length) if index == last else length
        if not isinstance(a, int) or not isinstance(b, int) or not 0 <= a < b <= length:
            raise ValueError(f"Invalid character interval {unit['id']} [{a}, {b}), length {length}")
        if unit["kind"] == "image" and (a, b) != (0, 1):
            raise ValueError(f"Image cannot have character offsets: {span}")
        result.append((unit["id"], a, b))
    return result


def subtract_intervals(start, end, intervals):
    cursor = start
    for a, b in sorted(intervals):
        if b <= cursor or a >= end:
            continue
        if a > cursor:
            yield cursor, min(a, end)
        cursor = max(cursor, b)
        if cursor >= end:
            return
    if cursor < end:
        yield cursor, end


def evidence_check(items, unit_map, part, label):
    if not isinstance(items, list):
        raise ValueError(f"Evidence must be a list: {label}")
    for evidence in items:
        unit = unit_map.get(evidence["unit"])
        quote = evidence.get("quote")
        if not unit or unit["part"] != part:
            raise ValueError(f"Invalid evidence unit: {label}: {evidence}")
        if unit["kind"] == "image":
            if evidence.get("medium") != "image_transcription":
                raise ValueError(f"Image evidence needs explicit transcription medium: {label}")
            source_text = unit.get("reviewed_transcription") or ""
        else:
            source_text = unit["text"]
        if not quote or quote not in source_text:
            raise ValueError(f"Evidence not verbatim in {evidence['unit']}: {label}: {quote!r}")


def metadata_check(account, unit_map, part):
    event = account["event_date"]
    location = account["location"]
    required_date = {"text", "year", "month", "day", "year_end", "precision", "qualifier", "evidence"}
    required_place = {"text", "country", "state_province", "county", "locality", "evidence"}
    if not required_date <= event.keys() or not required_place <= location.keys():
        raise ValueError(f"Missing metadata fields: {account['key']}")
    evidence_check(event["evidence"], unit_map, part, account["key"] + " event date")
    evidence_check(location["evidence"], unit_map, part, account["key"] + " location")
    if any(event[k] is not None for k in ("text", "year", "month", "day", "year_end")) and not event["evidence"]:
        raise ValueError(f"Unsourced event date: {account['key']}")
    if any(location[k] is not None for k in ("text", "country", "state_province", "county", "locality")) and not location["evidence"]:
        raise ValueError(f"Unsourced location: {account['key']}")
    for k, minimum, maximum in (("year", 1, 2100), ("year_end", 1, 2100), ("month", 1, 12), ("day", 1, 31)):
        value = event[k]
        if value is not None and (type(value) is not int or not minimum <= value <= maximum):
            raise ValueError(f"Invalid {k}: {account['key']}: {value}")
    if event["day"] is not None and event["month"] is None:
        raise ValueError(f"Day without month: {account['key']}")
    if all(event[k] is not None for k in ("year", "month", "day")):
        date(event["year"], event["month"], event["day"])
    if event["year_end"] and event["year"] and event["year_end"] < event["year"]:
        raise ValueError(f"Reversed date range: {account['key']}")
    for item in account.get("other_dates", []):
        if item["role"] not in {"report", "publication", "background"}:
            raise ValueError(f"Unknown date role: {account['key']}")
        evidence_check(item["evidence"], unit_map, part, account["key"] + " other date")
        if not item["evidence"]:
            raise ValueError(f"Unsourced other date: {account['key']}")


def group_retellings(accounts):
    """Group only explicitly reviewed same-account links, never similar text."""
    parents = {a["id"]: a["id"] for a in accounts}

    def representative(aid):
        while parents[aid] != aid:
            parents[aid] = parents[parents[aid]]
            aid = parents[aid]
        return aid

    for account in accounts:
        for relation in account["related_accounts"]:
            if relation["relationship"] == "same_account_retelling":
                left, right = representative(account["id"]), representative(relation["id"])
                parents[max(left, right)] = min(left, right)
    grouped = defaultdict(list)
    for account in accounts:
        group_id = "group-" + representative(account["id"])
        account["account_group_id"] = group_id
        grouped[group_id].append(account["id"])
    return [{"id": gid, "member_ids": sorted(members),
             "interpretation": "Known retellings of a source account; not a globally unique incident identifier"}
            for gid, members in sorted(grouped.items())]


def build(root=ROOT, built_at=None):
    source_path = f"{BASE}/source-units.json"
    source = read(root, source_path)
    units = source["units"]
    unit_map = {u["id"]: u for u in units}
    if len(unit_map) != len(units):
        raise ValueError("Repeated source unit IDs")
    order = {u["id"]: index for index, u in enumerate(units)}
    readable = ReadableText(root, units)
    for document in source["documents"]:
        if sha(root / document["path"]) != document["sha256"]:
            raise ValueError(f"PDF changed after extraction: {document['path']}")
    audit = read(root, "research/bobbie-short-completeness-audit.json")
    if sha(root / LEGACY) != audit["catalog_sha256"]:
        raise ValueError("Legacy catalog changed after audit")

    accounts, contexts, images, reviews = [], [], {}, []
    allocations = defaultdict(list)
    context_allocations = defaultdict(list)
    keys = {}
    assigned_shard_units = set()
    for shard in SHARDS:
        path = f"research/bobbie-rebuild-{shard}.json"
        review = read(root, path)
        shard_path = f"{BASE}/{shard}-units.json"
        shard_units = read(root, shard_path)
        shard_ids = {u["id"] for u in shard_units}
        if shard_ids & assigned_shard_units:
            raise ValueError("Review shards overlap")
        assigned_shard_units |= shard_ids
        if review["shard"] != shard or review["source_units_sha256"] != sha(root / shard_path):
            raise ValueError(f"Review does not match source shard: {shard}")
        if not review["coverage"]["read_all_text_units"]:
            raise ValueError(f"Text review unfinished: {shard}")
        if review["coverage"].get("unresolved"):
            raise ValueError(f"Review has unresolved work: {shard}")
        reviews.append({"shard": shard, "path": path, "sha256": sha(root/path),
                        "reviewed_on": review["reviewed_on"], "review_method": review["review_method"],
                        "source_units_path": shard_path, "source_units_sha256": sha(root/shard_path)})
        for item in review["images"]:
            uid = item["unit"]
            if uid in shard_ids and unit_map[uid]["kind"] == "image" and item["review"] == "visual" and isinstance(item.get("transcription"), str):
                unit_map[uid]["reviewed_transcription"] = item["transcription"]
        for account in review["accounts"]:
            key = f"{shard}/{account['key']}"
            if key in keys:
                raise ValueError(f"Repeated review key: {key}")
            if account["account_type"] not in ACCOUNT_TYPES or account["incident_scope"] not in SCOPE_TYPES:
                raise ValueError(f"Unknown account classification: {key}")
            pieces = [piece for span in account["spans"] for piece in expand_span(span, units, order)]
            if not pieces or any(uid not in shard_ids for uid, _, _ in pieces):
                raise ValueError(f"Account spans outside shard: {key}")
            pieces.sort(key=lambda p: (order[p[0]], p[1]))
            first_uid, first_char, _ = pieces[0]
            part = unit_map[first_uid]["part"]
            image_only = not any(unit_map[p[0]]["kind"] == "text" for p in pieces)
            if image_only and not all(unit_map[uid].get("reviewed_transcription") for uid, _, _ in pieces):
                raise ValueError(f"Image-only account needs visually reviewed transcribed source: {key}")
            metadata_check(account, unit_map, part)
            account_id = f"bs-{first_uid}-{first_char:05d}"
            if account_id in {a["id"] for a in accounts}:
                raise ValueError(f"Accounts start at identical source positions: {key}")
            keys[key] = account_id
            pages = sorted({unit_map[uid]["page"] for uid, _, _ in pieces})
            document = next(d for d in source["documents"] if d["part"] == part)
            narrative_pieces = []
            fragment_provenance = []
            for uid, a, b in pieces:
                allocations[uid].append((a, b, account_id))
                if unit_map[uid]["kind"] == "text":
                    text, text_provenance = readable.fragment(uid, a, b)
                    narrative_pieces.append(text)
                    fragment_provenance.append({"unit": uid, "kind": "text", "start_char": a, "end_char": b, **text_provenance})
                elif image_only:
                    narrative_pieces.append(unit_map[uid]["reviewed_transcription"])
                    fragment_provenance.append({"unit": uid, "kind": "image", "method": "manual_image_transcription"})
            record = {"id": account_id, "review_key": key, "title": account["title"],
                      "account_type": account["account_type"], "incident_scope": account["incident_scope"],
                      "source": {"part": part, "pdf": document["path"], "pdf_sha256": document["sha256"],
                                 "physical_pages": pages, "spans": account["spans"],
                                 "fragments": fragment_provenance},
                      "event_date": account["event_date"], "location": account["location"],
                      "other_dates": account.get("other_dates", []),
                      "narrative": "\n\n".join(narrative_pieces), "notes": account.get("notes", []),
                      "related_accounts": [], "image_attachments": [],
                      "shared_source_note": account.get("shared_source_note"),
                      "_related_keys": account.get("related_keys", [])}
            accounts.append(record)
        for context in review["context"]:
            if context["category"] not in CONTEXT_TYPES:
                raise ValueError(f"Unknown context category: {shard}: {context['category']}")
            for uid, a, b in expand_span(context, units, order):
                if uid not in shard_ids:
                    raise ValueError(f"Context spans outside shard: {shard}: {uid}")
                context_allocations[uid].append((a, b, context["category"], context["note"]))
        for item in review["images"]:
            uid = item["unit"]
            if uid not in shard_ids or unit_map[uid]["kind"] != "image" or uid in images:
                raise ValueError(f"Invalid or repeated image review: {uid}")
            if item["review"] not in {"visual", "metadata_only"}:
                raise ValueError(f"Invalid image review method: {uid}")
            image_entry = dict(item)
            image_entry["account_review_key"] = f"{shard}/{item['account_key']}" if item.get("account_key") else None
            image_entry["part"] = unit_map[uid]["part"]
            image_entry["physical_page"] = unit_map[uid]["page"]
            image_entry["source_image_key"] = unit_map[uid]["image_key"]
            images[uid] = image_entry
    if assigned_shard_units != set(unit_map):
        raise ValueError("Source units not partitioned by reviews")
    if set(images) != {u["id"] for u in units if u["kind"] == "image"}:
        raise ValueError("Missing image review")

    account_map = {a["id"]: a for a in accounts}
    for account in accounts:
        for related in account.pop("_related_keys"):
            other_key = related["key"]
            if "/" not in other_key:
                other_key = account["review_key"].split("/")[0] + "/" + other_key
            if other_key not in keys or related["relationship"] not in RELATIONSHIPS:
                raise ValueError(f"Invalid account relationship: {account['id']}: {related}")
            if keys[other_key] == account["id"]:
                raise ValueError("Account relates to itself")
            account["related_accounts"].append({"id": keys[other_key], "relationship": related["relationship"], "note": related["note"]})
    # Optional parent review adds cross-shard relationships without rewriting agents' files.
    relations_path = "research/bobbie-rebuild-relations.json"
    relations = read(root, relations_path) if (root/relations_path).exists() else {"relationships": []}
    for relation in relations["relationships"]:
        left, right = keys[relation["from"]], keys[relation["to"]]
        if left == right or relation["relationship"] not in RELATIONSHIPS:
            raise ValueError(f"Invalid cross-shard relationship: {relation}")
        for source_id, target_id in ((left, right), (right, left)):
            value = {"id": target_id, "relationship": relation["relationship"], "note": relation["note"]}
            if value not in account_map[source_id]["related_accounts"]:
                account_map[source_id]["related_accounts"].append(value)
    # Within-shard relations are also made symmetric.
    for account in accounts:
        for relation in list(account["related_accounts"]):
            reciprocal = dict(relation, id=account["id"])
            if reciprocal not in account_map[relation["id"]]["related_accounts"]:
                account_map[relation["id"]]["related_accounts"].append(reciprocal)
    for image in images.values():
        image["account_id"] = keys[image["account_review_key"]] if image["account_review_key"] else None
        if image["account_id"]:
            account_map[image["account_id"]]["image_attachments"].append(image["unit"])
    account_groups = group_retellings(accounts)

    overlaps, ledger, uncovered = [], [], []
    for unit in units:
        uid = unit["id"]
        length = len(unit["text"]) if unit["kind"] == "text" else 1
        assigned = sorted(allocations[uid])
        for i, (a, b, aid) in enumerate(assigned):
            for c, d, bid in assigned[i+1:]:
                if c >= b:
                    break
                if aid == bid or not (account_map[aid]["shared_source_note"] and account_map[bid]["shared_source_note"]):
                    raise ValueError(f"Unexplained overlapping account text: {uid}: {aid} and {bid}")
                overlaps.append({"unit": uid, "start_char": max(a, c), "end_char": min(b, d), "accounts": [aid, bid]})
        accounted = [(a, b) for a, b, _ in assigned]
        context_ids = []
        for a, b, category, note in context_allocations[uid]:
            for c, d in subtract_intervals(a, b, accounted):
                # First context annotation wins where context ranges overlap.
                accounted.append((c, d))
                context_id = f"context-{uid}-{c:05d}"
                context_ids.append(context_id)
                context_text, text_provenance = readable.fragment(uid, c, d) if unit["kind"] == "text" else (None, {"method": "image"})
                contexts.append({"id": context_id, "unit": uid, "part": unit["part"], "physical_page": unit["page"],
                                 "start_char": c, "end_char": d, "category": category, "note": note,
                                 "text": context_text, "text_provenance": text_provenance})
        # A reviewed image is independently accounted for by its inventory entry.
        if unit["kind"] == "image" and uid in images:
            accounted.append((0, 1))
        gaps = list(subtract_intervals(0, length, accounted))
        substantive_gaps = [(a, b) for a, b in gaps if unit["kind"] == "image" or unit["text"][a:b].strip()]
        if substantive_gaps:
            uncovered.append({"unit": uid, "intervals": substantive_gaps})
        ledger.append({"unit": uid, "part": unit["part"], "physical_page": unit["page"], "kind": unit["kind"],
                       "account_ids": sorted({aid for _, _, aid in assigned}), "context_ids": context_ids,
                       "image_reviewed": images.get(uid, {}).get("review"), "uncovered": substantive_gaps})
    if uncovered:
        raise ValueError(f"Unclassified source text: {json.dumps(uncovered[:15])}; {len(uncovered)} units total")

    legacy_rows = read(root, LEGACY)
    account_grams = {a["id"]: grams(a["narrative"]) for a in accounts}
    crosswalk = []
    for row in legacy_rows:
        oldgrams = grams(row["narrative"])
        page_start, page_end = row["source"]["page_start"], row["source"]["page_end"]
        linked = []
        for account in accounts:
            if account["source"]["part"] != row["source"]["pdf"]:
                continue
            if not any(page_start <= p <= page_end for p in account["source"]["physical_pages"]):
                continue
            newgrams = account_grams[account["id"]]
            common = len(oldgrams & newgrams)
            if common >= 10 or (common >= 2 and common / max(1, len(newgrams)) >= .5):
                linked.append({"account_id": account["id"], "matching_distinct_five_word_sequences": common,
                               "fraction_of_account_sequences": round(common/max(1,len(newgrams)), 4)})
        crosswalk.append({"legacy_id": row["id"], "source": row["source"], "text_overlap_links": linked,
                          "interpretation": "Source-text overlap only; not a one-to-one incident identity or field inheritance"})

    page_ledger = []
    for document in source["documents"]:
        for page in range(1, document["pages"]+1):
            rows = [r for r in ledger if r["part"] == document["part"] and r["physical_page"] == page]
            page_ledger.append({"part": document["part"], "physical_page": page, "units": len(rows),
                                "account_ids": sorted({aid for r in rows for aid in r["account_ids"]}),
                                "context_fragments": sum(len(r["context_ids"]) for r in rows),
                                "images": sum(r["kind"] == "image" for r in rows),
                                "all_source_units_accounted_for": True})
    built_at = built_at or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    accounts.sort(key=lambda a: (order[a["source"]["fragments"][0]["unit"]], a["source"]["fragments"][0].get("start_char", 0)))
    catalog = {"schema_version": 1, "dataset_id": "bobbie-short-reviewed-accounts",
               "built_at": built_at, "unit": "source account, not independently verified or globally deduplicated incident",
               "scope": "The two hash-pinned local PDF books only; not the entire Bigfoot Encounters website",
               "narrative_method": "Ordinary PDF text aligned character-for-character to reviewed layout fragments, allowing whitespace/hyphen differences; ambiguous paragraphs retain layout text. Image-only accounts use explicitly reviewed manual image transcriptions. Evidence quotes use stable layout units or identified image transcriptions.",
               "source_documents": source["documents"], "accounts": accounts}
    manifest = {"schema_version": 1, "built_at": built_at, "catalog_path": OUTPUT,
                "source_unit_path": source_path, "source_unit_sha256": sha(root/source_path),
                "ordinary_source_text": [{"path": p, "sha256": sha(root/p)} for p in readable.paths],
                "source_documents": source["documents"], "legacy_catalog": {"path": LEGACY, "sha256": sha(root/LEGACY), "preserved": True},
                "reviews": reviews,
                "counts": {"source_pages": len(page_ledger), "source_units": len(units), "source_accounts": len(accounts),
                           "by_part": dict(Counter(a["source"]["part"] for a in accounts)),
                           "by_account_type": dict(Counter(a["account_type"] for a in accounts)),
                           "by_incident_scope": dict(Counter(a["incident_scope"] for a in accounts)),
                           "account_groups": len(account_groups),
                           "groups_with_known_retellings": sum(len(g["member_ids"]) > 1 for g in account_groups),
                           "date_precision": dict(Counter(a["event_date"]["precision"] for a in accounts)),
                           "accounts_with_event_year": sum(a["event_date"]["year"] is not None for a in accounts),
                           "accounts_with_named_location": sum(a["location"]["text"] is not None for a in accounts),
                           "context_fragments": len(contexts), "image_resources": len(images),
                           "narrative_fragment_methods": dict(Counter(f["method"] for a in accounts for f in a["source"]["fragments"])),
                           "image_reviews": dict(Counter(i["review"] for i in images.values())),
                           "legacy_rows": len(legacy_rows), "legacy_rows_with_account_text_overlap": sum(bool(r["text_overlap_links"]) for r in crosswalk),
                           "intentional_shared_source_intervals": len(overlaps), "unclassified_units": 0},
                "limitations": ["Source accounts are reports/claims, not verified sightings; no truth assessment is implied.",
                                "One account can describe multiple episodes; retellings remain linked records, and global deduplication is not complete.",
                                "All extracted paragraphs are reviewed and conserved as account or context; this is not mathematical proof that every brief embedded incident was separated correctly.",
                                "No dates, geography, measurements, behavioral labels or coordinates are inherited from the legacy catalog.",
                                "Unknown dates and locations stay null; chronology and geographic analyses must respect stated precision and account type.",
                                "PDF source text may contain typographic/extraction errors; manual image transcriptions are identified separately.",
                                "This local rebuild is not a new web scrape or an upstream source update."],
                "validation": {"pdf_hashes_match": True, "legacy_hash_matches_audit": True,
                               "source_coverage_complete": True, "metadata_quotes_verbatim": True,
                               "unexplained_account_overlaps": 0}}
    if (root/relations_path).exists():
        manifest["relationship_review"] = {"path": relations_path, "sha256": sha(root/relations_path)}
    external_path = "research/bobbie-rebuild-external-verification.json"
    if (root/external_path).exists():
        manifest["external_verification"] = {"path": external_path, "sha256": sha(root/external_path)}
    save(root/OUTPUT, catalog)
    save(root/f"{BASE}/context.json", contexts)
    save(root/f"{BASE}/images.json", list(images.values()))
    save(root/f"{BASE}/coverage-ledger.json", {"units": ledger, "pages": page_ledger, "intentional_account_overlaps": overlaps})
    save(root/f"{BASE}/legacy-crosswalk.json", crosswalk)
    save(root/f"{BASE}/account-groups.json", account_groups)
    manifest["catalog_sha256"] = sha(root/OUTPUT)
    manifest["artifacts"] = [{"path": path, "sha256": sha(root/path)} for path in
                             (OUTPUT, f"{BASE}/context.json", f"{BASE}/images.json", f"{BASE}/coverage-ledger.json", f"{BASE}/legacy-crosswalk.json", f"{BASE}/account-groups.json")]
    save(root/f"{BASE}/manifest.json", manifest)
    return manifest


if __name__ == "__main__":
    result = build()
    print(json.dumps({"catalog": result["catalog_path"], "sha256": result["catalog_sha256"], "counts": result["counts"]}, indent=2))
