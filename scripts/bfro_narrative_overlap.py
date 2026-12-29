"""Screen all observations for substantial verbatim overlap, independent of geometry."""
import re
from collections import Counter, defaultdict
from itertools import combinations

DECISIONS = {
    (70, 1603): ('repeated_primary_account', 'Same creek-side sound encounter, with minor wording differences and additional follow-up in 1603.'),
    (1299, 1506): ('partial_passage_overlap', 'Shared January 2000 secondhand account; 1506 additionally describes a firsthand July 1983 road encounter. Do not collapse these into one account.'),
    (1551, 2176): ('repeated_primary_account', 'Repeated two-episode narrative, already reviewed.'),
    (1776, 1777): ('repeated_primary_account', 'Repeated family encounter narrative, already source-linked; 1777 expands the account.'),
    (5452, 5453): ('repeated_primary_account', 'Same 1969 highway encounter with minor wording differences; 5453 adds other secondhand stories. Do not infer one date for all included stories.'),
    (6417, 6478): ('repeated_primary_account', 'Identical normalized observation, already reviewed.'),
    (26823, 28200): ('linked_witness_accounts', 'Source explicitly links father and son accounts; shared wording is not independent textual corroboration.'),
}


def screen(rows):
    inverted, sizes = defaultdict(list), {}
    for rid, row in rows.items():
        words = re.findall(r'\w+', (row['observed'] or '').casefold())
        spans = {tuple(words[i:i+12]) for i in range(max(0, len(words)-11))}
        sizes[rid] = len(spans)
        for span in spans:
            inverted[span].append(rid)
    shared = Counter()
    for ids in inverted.values():
        if 1 < len(ids) < 16:
            shared.update(combinations(sorted(ids), 2))
    candidates = []
    for pair, count in sorted(shared.items()):
        ratio = count / min(sizes[rid] for rid in pair)
        if count < 20 or ratio < .4:
            continue
        assert pair in DECISIONS, ('New narrative overlap needs review', pair)
        disposition, reason = DECISIONS[pair]
        candidates.append({'report_ids': list(pair), 'shared_12_word_spans': count,
                           'shorter_observation_containment': ratio,
                           'disposition': disposition, 'reason': reason,
                           'source_hashes': {str(rid): rows[rid]['provenance']['sha256'] for rid in pair}})
    assert {tuple(c['report_ids']) for c in candidates} == set(DECISIONS)
    return {'reports_screened': len(rows), 'method': '12-word contiguous spans, excluding spans shared by 16 or more reports; at least 20 shared spans and 40% containment of the shorter observation.',
            'limitation': 'Detects substantial verbatim reuse, not paraphrases, witness identity, or independently verified events. Every candidate has a reviewed disposition. Original reports remain intact.',
            'candidate_pairs': candidates}
