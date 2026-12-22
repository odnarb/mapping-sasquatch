"""Second-pass BFRO text triage, offline and source-preserving.

Run python -B scripts/vocal_bfro_recall.py --reports PATH from the checkout
root. Point at the numbered, reviewed JSONs used with vocal_bfro.py. Neither
the title index nor the first-pass queue contains enough evidence on its own.

Even direct_claim means only nearby cues in a clause. Cross-section links are
weak co-occurrences. Proximity and wording cannot establish timing, ownership,
content, reuse, availability or recording rights. File strings are sparse in
plain text. The same spelling, especially ignoring case, is not a fingerprint.
Outputs include only IDs, feature categories, field names and distances.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

import vocal_bfro as original

OUT = original.OUT.with_name("bfro-recall.json")
SECTIONS = original.SECTIONS + ("other_witnesses", "time_and_conditions", "environment")
ORDER = ("direct_claim", "same_section", "cross_section", "secondhand",
         "other_event", "negative_or_planned", "comparison", "device_only", "ambiguous")

EXPANDED = re.compile(
    r"\b(?:[gj]ibber\w*|[gj]abber\w*|chit[- ]?chat\w*|mutter\w*|murmur\w*|"
    r"gibber[- ]?jabber|gobbled[yi]gook|jibber[- ]?jabber|gabb?l(?:ing|ed)|"
    r"arguing|chattering|garbled|unintelligible|incoherent|conversing|"
    r"conversational|bicker\w*|(?:two|back and forth|having a|in a) conversation|"
    r"(?:unknown|strange|odd|foreign|different|primitive) (?:tongue|words?)|"
    r"(?:hear|heard|sounded? like|seemed? to be|apparently|almost like|like|was|were) "
    r"(?:(?:a|an|some|two|several|people|men|them|someone|something|somebody|human|person|"
    r"man|woman|it|they|other|having|holding|in|foreign|deep|low|loud|odd|strange) ){0,4}"
    r"(?:talking|speaking|whispering|conversation|arguing|words?|dialogue?|chanting)|"
    r"(?:speak|speaking|talk|talking|spoke|talked) (?:to each other|to one another|back and forth)|"
    r"(?:understand|make out|decipher) (?:any |the |a |individual )?(?:words?|what)|"
    r"(?:spoke|speaking|talking) (?:a |an )?(?:foreign|unknown|strange|odd)|"
    r"(?:almost |very )?(?:human|ape|speech|talk|voice)[- ]like (?:speech|talk|voices?|conversation))\b", re.I)
MEDIA = re.compile(
    r"\b(?:record(?:ing[s]?|ed)?|sounds? files?|audio(?:tapes?|files?|clip[s]?)?|"
    r"(?:on|the|that|a|my|his|her|their|our) tapes?|taped|tap(?:ing|es)|"
    r"videos?|videotap\w*|footage|filming|filmed|mp[34]|wav|voicemail|voice mail|"
    r"soundtracks?|sound clips?|spectrograms?)\b", re.I)
DEVICE = re.compile(
    r"\b(?:audio recorders?|digital (?:voice )?recorders?|recorders?|"
    r"voice[- ]activated|microphones?|mics?|cassette[s]?|dictaphone|"
    r"trail[- ]?(?:cams?|cameras?)|dash[- ]?cam(?:era)?|camcorders?|"
    r"security cameras?|doorbell cameras?|body[- ]?cam(?:era)?|answering machine|"
    r"recording devices?|tape recorders?|running (?:a |the |my )?camera|cctv|"
    r"(?:cell ?phone|smart ?phone|phone|mobile) (?:mic(?:rophone)?|voice memo|video|"
    r"audio|record(?:ed|ing|er)?|captured|picked up)|voice memos?)\b", re.I)

# A device mention alone is not evidence of operation or capture.
ACTIVE = re.compile(
    r"\b(?:recorded|taped|filmed|caught on (?:video|camera|tape)|"
    r"(?:captured|picked up|caught|obtained|got|made|kept|saved|reviewed|analyzed|supplied|"
    r"provided|sent|received|included|submitted|gave|shared|contains?|replayed)"
    r"\b[^.!?]{0,65}\b(?:recordings?|audio|tapes?|files?|clips?|videos?|sounds?|footage)|"
    r"(?:recorder|recording|tape|audio|video|microphone|phone|voice memo)\b[^.!?]{0,50}"
    r"\b(?:picked up|captured|caught|revealed|contains?|confirmed|shows?|sent|submitted)|"
    r"(?:i|we|the witness|he|she) (?:also |successfully |actually |did |managed to |"
    r"was able to |were able to )?(?:record|started recording|began recording)|"
    r"(?:my|our|his|her|their|witness'?s?) (?:own )?(?:audio|recording|tape|video)|"
    r"(?:have|has|had) (?:(?:a|an|the|some|several|these|those|my|their|our|digital|"
    r"clear|short|good|poor|original|actual|sound|audio) ){0,4}(?:recordings?|tapes?|clips?|files?)|"
    r"(?:left|had|kept) (?:my |our |a |the )?(?:(?:audio|digital|voice) )?recorder (?:running|on))\b",
    re.I)
NEGATIVE = re.compile(
    r"\b(?:tried|trying|attempt\w*|unsuccess\w*|failed|unable|wish\w*|would have|could have|"
    r"should have|would like|if (?:only|i|we)|never (?:recorded|got|had|captured)|"
    r"no (?:audio|recording|tape|video|camera|recorder)|nothing (?:on|was recorded)|"
    r"(?:not|didn't|couldn't|wasn't|don't|can't|cannot|wouldn't|weren't|hasn't|hadn't)"
    r"\b[^.!?]{0,45}\b(?:record\w*|audio|camera|tape|capture\w*|pick\w*|hear|got)|"
    r"erased|deleted|lost the|(?:was|were|got) lost|taped over|batter(?:y|ies) (?:died|dead|ran out)|"
    r"too quiet|too late|nothing (?:was )?captured|plan(?:ned)? to|hope to|"
    r"(?:sending|loaning|offered|suggested|recommended|will (?:send|try|record|have|set)))\b", re.I)
REFERENCE = re.compile(
    r"\b(?:sierra|sam[ua]rai sounds?|documentar\w*|sound ?board|you ?tube|"
    r"web ?site|internet|online|BFRO (?:site|recordings?|web)|your (?:site|audio|recordings?)|"
    r"(?:on|from) (?:the |a |your |this )?(?:web|site|TV|page|show)|"
    r"play\b[^.!?]{0,35}\brecordings?|"
    r"(?:compared|similar|identical) to|sounded (?:just |exactly )?like|played (?:him|her|"
    r"them|me|a|the)|play (?:some |a |the )?recordings?|(?:listening|listened) to (?:the |some )?recordings?|"
    r"recording (?:he|she|they) (?:was|were) (?:talking|speaking) about|"
    r"like (?:a|the) (?:tape|recording|video)|song|music|commercial|movie)\b", re.I)
OTHER = re.compile(
    r"\b(?:elsewhere|another (?:trip|time|night|occasion|recording|area|case)|"
    r"(?:different|previous|prior|earlier|separate|other) (?:trip|recordings?|incident|"
    r"report|occasion|event|night|area|time)|recorded (?:in the past|before)|"
    r"account of (?:his|her|their|my|the) (?:encounters?|sightings?)|"
    r"recorded (?:the |a |our )?(?:interview|account|statement|weather|temperature)|"
    r"(?:recorded|captured|got) (?:an? |the |some )?(?:howls?|screams?|"
    r"knocks?|whoops?|whistles?|growls?)|(?:howl|scream|knock|whoop) recording)\b", re.I)
LINK = re.compile(r"\b(?:supplied|provided|gave|sent|received|attached|submitted|"
                  r"reviewed|analy[sz]ed|emailed|uploaded|shared|cop(?:y|ies))\b", re.I)
NONMEDIA = re.compile(r"\b(?:on record|off the record|for the record|track record|"
                      r"record (?:high|low|of|book)|recorded history|recorded temperature)\b", re.I)
FILE_REF = re.compile(
    r"\b(?:https?://[^\s<>\x22]+?|[\w][\w.-]*)\.(?:wav|mp3|m4a|mp4|wma|flac|ogg|aif)\b",
    re.I)


def fields(report):
    item = report.get("proposed") or report
    source = item.get("source_fields") or {}
    for section in SECTIONS:
        raw = item.get(section) or source.get(section)
        if isinstance(raw, str) and raw.strip():
            text = " ".join(original.BIO.split(raw, 1)[0].split()).replace("\u2019", "'")
            yield section, text


def gap(a, b):
    return max(0, a.start()-b.end(), b.start()-a.end())


def clause(text, hit):
    """Respect sentence boundaries instead of pooling a whole section."""
    left = max(0, hit.start()-180)
    right = min(len(text), hit.end()+180)
    before = re.split(r"[.!?;]\s+|\s+but\s+", text[left:hit.start()], flags=re.I)[-1]
    after = re.split(r"[.!?;]\s+|\s+but\s+", text[hit.end():right], maxsplit=1, flags=re.I)[0]
    lo, hi = hit.start()-len(before), min(right, hit.end()+len(after))
    return lo, hi, text[lo:hi]


def classify_link(section, span, has_device, same_clause, distance, speech_section):
    flags = dict(active=bool(ACTIVE.search(span)), exchange=bool(LINK.search(span)),
                 negative=bool(NEGATIVE.search(span)), comparison=bool(REFERENCE.search(span)),
                 other=bool(OTHER.search(span) or original.OTHER.search(span)))
    if flags["negative"]:
        kind = "negative_or_planned"
    elif flags["comparison"]:
        kind = "comparison"
    elif flags["other"]:
        kind = "other_event"
    elif not flags["active"]:
        kind = "device_only" if has_device else "ambiguous"
    elif "other_stories" in (section, speech_section):
        kind = "secondhand"
    elif distance is None:
        kind = "cross_section"
    elif same_clause and distance <= 90:
        kind = "direct_claim"
    else:
        kind = "same_section"
    return kind, [k for k, enabled in flags.items() if enabled]


def classify(report):
    sections = dict(fields(report))
    speech = [(section, c, label) for section, text in sections.items()
              for label, pattern in (("original", original.SPEECH), ("expanded", EXPANDED))
              for c in pattern.finditer(text)]
    if not speech:
        return None
    links = []
    for section, text in sections.items():
        devices = list(DEVICE.finditer(text))
        noise = list(NONMEDIA.finditer(text))
        media = [m for pat in (MEDIA, FILE_REF) for m in pat.finditer(text)
                 if not any(gap(m, d) == 0 for d in devices + noise)]
        for m in devices + media:
            lo, hi, span = clause(text, m)
            for source, cue, vocabulary in speech:
                distance = gap(m, cue) if source == section else None
                same = source == section and lo <= cue.start() and cue.end() <= hi
                kind, evidence = classify_link(section, span, m in devices, same, distance, source)
                relation = ("cross" if distance is None else "same_clause" if same else
                            "distant" if distance > 160 else "nearby")
                links.append(dict(queue=kind, media_section=section, speech_section=source,
                                  gap_chars=distance, relation=relation, evidence=evidence,
                                  speech=vocabulary, media="device" if m in devices else "media"))
    if not links:
        return {"queue": "speech_only"}

    def rank(row):
        d = row["gap_chars"]
        return (ORDER.index(row["queue"]), d is None, "exchange" not in row["evidence"],
                d if d is not None else 0, row["speech"] != "original")

    best = min(links, key=rank)
    return dict(best, flags_elsewhere=sorted({v for link in links for v in link["evidence"]}
                                             - set(best["evidence"])))


def scan(folder):
    count = skipped = speech = 0
    baseline = Counter()
    refs = {}
    leads = []
    for path in sorted(folder.glob("*.json")):
        if not path.stem.isascii() or not path.stem.isdigit():
            continue
        number = int(path.stem)
        record = json.loads(path.read_text(encoding="utf-8-sig"))
        if str(record.get("id", record.get("bfroReportId"))) != str(number):
            raise ValueError("ID mismatch in " + path.name)
        if record.get("status") not in (None, "current", "parsed"):
            skipped += 1
            continue
        count += 1
        prior = (original.classify(record) or {}).get("queue", "none")
        baseline[prior] += 1
        for _, text in fields(record):
            for ref in FILE_REF.finditer(text):
                refs.setdefault(ref[0], set()).add(number)
        hit = classify(record)
        if not hit:
            continue
        speech += 1
        if hit["queue"] != "speech_only":
            leads.append(dict(id=number, baseline=prior, **hit))
    if not count:
        raise ValueError("Supply numbered BFRO JSON reports. The title index alone is insufficient.")
    leads.sort(key=lambda x: (ORDER.index(x["queue"]), x["id"]))
    referenced = set().union(*refs.values())
    folded = {}
    for token, ids in refs.items():
        folded.setdefault(token.casefold(), set()).update(ids)
    shared = [dict(form="url_path" if "://" in token else "filename", ids=sorted(ids))
              for token, ids in folded.items() if len(ids) > 1]
    return dict(scanned=count, skipped_noncurrent=skipped, baseline=dict(baseline),
                explicit_refs=dict(distinct=len(refs), reports=len(referenced),
                                   exact_shared=[sorted(ids) for ids in refs.values() if len(ids) > 1],
                                   casefold_shared=shared,
                                   paired_ids=[r["id"] for r in leads if r["id"] in referenced]),
                speech_reports=speech, paired_reports=len(leads),
                paired_baseline=dict(Counter(r["baseline"] for r in leads)),
                paired_counts=dict(Counter(r["queue"] for r in leads)), leads=leads)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reports", type=Path, default=original.ROOT / "public/bfro-reviewed/reports")
    args = parser.parse_args()
    try:
        result = scan(args.reports)
    except (OSError, ValueError) as err:
        parser.error(str(err))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
    for key, value in result.items():
        if key != "leads":
            print(key, value)


if __name__ == "__main__":
    main()
