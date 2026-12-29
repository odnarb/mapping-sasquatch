"""Summarize field coverage and text cues from the two reviewed local collections.

Run 'python -B scripts/scan_report_details.py' to rebuild the Markdown report.
Use --check to verify it without writing. No network or local submissions.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
BFRO = ROOT / 'data/analysis/bfro-refresh/update-20261212/reviewed-dataset'
SHORT = ROOT / 'data/analysis/bobbie-short-rebuild'
OUTPUT = ROOT / 'docs/report-capture-research.md'

# Short, auditable keyword groups. Rows can overlap, including different senses
# of the same word. Do not use these labels to classify individual reports.
GROUPS = {
    'Setting and sequence': {
        'Duration in seconds or minutes': r'seconds?|minutes?',
        'Distances or sizes in conventional units': r'feet|foot|yards?|miles?|met(?:er|re)s?|inches|ft|yds?',
        'Weather or visibility': r'fog(?:gy)?|rain(?:ing|y)?|snow(?:ing|y)?|windy|overcast|visibility|mist(?:y)?',
        'Light source': r'flashlights?|headlights?|moonlight|daylight|spotlights?|streetlights?',
        'Road or trail': r'roads?|highways?|trails?|paths?|driveways?',
        'Water feature': r'creeks?|streams?|lakes?|rivers?|ponds?|marsh(?:es)?|swamps?',
        'Dogs or pets': r'dogs?|pets?',
    },
    'Sound and sensations': {
        'Howl, scream, roar or growl': r'(?:howl|scream|roar|growl)(?:s|ed|ing)?',
        'Whistle or whoop': r'whistl(?:e[ds]?|ing)|whoop(?:s|ed|ing)?',
        'Knocking, banging or tapping': r'knock(?:s|ed|ing)?|bang(?:s|ed|ing)?|tap(?:s|ped|ping)?',
        'Footsteps or footfalls': r'foot[ -]?(?:steps?|falls?)',
        'Silence or quiet': r'silence|silent|quiet',
        'Low pitch, rumble or vibration': r'low[ -](?:pitch(?:ed)?|frequency|tone)|rumbl(?:e[ds]?|ing)|vibrat(?:e[ds]?|ing|ions?)',
        'Explicit infrasound language': r'infra[ -]?sound|infrasonic',
        'Pressure, tingling or dizziness': r'pressure|tingl(?:e[ds]?|ing)|dizz(?:y|iness)|light[ -]?headed',
        'Smell or odor': r'smell(?:s|ed|ing)?|smelt|odou?rs?|stink(?:s|ing)?|stunk|stench',
    },
    'Reactions, impressions and unusual sights': {
        'Being watched (literal phrase)': r'being watched',
        'Fear, scared or afraid': r'fear(?:s|ed|ful)?|scared|afraid|frightened',
        'Terror or panic': r'terror|terrified|terrifying|panic(?:ked|king)?',
        'Dread or unease': r'dread|uneasy|unease|foreboding',
        'Unable to move or frozen': r'could(?: not|n.t) move|unable to move|frozen|froze|paraly[sz](?:ed|is)',
        'Mind-speak or telepathy': r'mind[ -]?speak(?:ing)?|telepath(?:y|ic|ically)?',
        'Orbs': r'orbs?',
        'UFO, UAP or flying saucer': r'u\.?f\.?os?|u\.?a\.?ps?|flying saucers?',
        'Lights in the sky or moving lights': r'lights? in the sky|(?:moving|floating|flashing|strange|unusual|glowing) lights?',
    },
    'Appearance, interaction and aftermath': {
        'Hair, fur or coat': r'hair(?:y)?|fur(?:ry)?|coats?',
        'Eyes or eye shine': r'eyes?|eye[ -]?shine',
        'Walking or running': r'walk(?:s|ed|ing)?|run(?:s|ning)?|ran',
        'Following or pacing': r'follow(?:ing|ed)|pac(?:ing|ed)',
        'Throwing or tossing': r'thro(?:w|ws|wing|wn)|threw|toss(?:es|ed|ing)?',
        'Tracks or prints': r'tracks?|foot[ -]?prints?|hand[ -]?prints?|prints?',
        'Broken vegetation': r'(?:broken|snapped|bent|twisted) (?:branches|branch|trees?|limbs?|saplings?|sticks?)',
        'Return visit or next day': r'went back|returned|came back|(?:next|following) (?:day|morning)',
        'Photo, recording or video': r'cameras?|photos?|photographs?|videos?|recordings?|audio|pictures?|footage',
    },
}

BIO = re.compile(r'(?im)^\s*about (?:the )?bfro investigator\b')


def clean(text):
    return ' '.join(BIO.split(text or '', maxsplit=1)[0].lower().split())


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def checked(path, expected):
    if sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(f'{path.name} differs from its reviewed manifest')
    return path


def build():
    manifest = read(BFRO / 'manifest.json')
    short_manifest = read(SHORT / 'manifest.json')
    catalog = read(checked(ROOT / short_manifest['catalog_path'], short_manifest['catalog_sha256']))
    book = catalog['accounts']
    reports = checked(BFRO / 'reports.jsonl', manifest['analysis_sha256'])
    with reports.open(encoding='utf-8-sig') as stream:
        rows = [json.loads(line) for line in stream]
    for records, total in ((rows, manifest['total']), (book, short_manifest['counts']['source_accounts'])):
        if len(records) != total or len({r['id'] for r in records}) != total:
            raise ValueError('Unexpected count or duplicate record ID')

    def field(name):
        return [clean(r['source_fields'].get(name)) for r in rows]

    observed = [clean(r['observed']) for r in rows]
    extra = field('also_noticed')
    followup = [clean(r['follow_up']) for r in rows]
    narratives = [' '.join(r['narrative'].lower().split()) for r in book]
    columns = (observed, extra, followup, narratives)
    lines = [
        '# What to capture in an encounter report',
        '',
        f'This offline scan covers all {len(rows):,} reviewed BFRO records ({manifest["source_snapshot"]}) '
        f'and all {len(book):,} Bobbie Short accounts ({catalog["built_at"][:10]}). '
        'No personal submissions enter the scan.',
        '',
        '## Form design',
        '',
        '- Begin with the account in the narrator’s own words. Offer optional prompts afterward so the form can preserve unexpected details.',
        '- Keep approximate dates, duration, place, activity, lighting, weather, witnesses and distance. Allow an estimate or an unknown answer.',
        '- Separate sounds heard from sensations felt. Preserve “infrasound” as a reporter’s description, with space for how it felt, when it occurred and any recording.',
        '- Ask about feeling watched, fear, terror, dread and “mind-speak” independently of a sighting or sound. Allow descriptions of orbs, lights or a UFO in the area even without a perceived connection.',
        '- Keep movement, appearance, interaction, animal reactions, traces and aftermath distinct. For files, record who captured them, what they show and how their timing relates to the event, without collecting names.',
        '',
        '## Coverage of supporting fields',
        '',
        'These BFRO counts include any nonempty text. A witness field can explicitly say the person was alone.',
        '',
        '| Field | Records with text |',
        '| --- | ---: |',
    ]
    for title, key in (
        ('Environment', 'environment'), ('Other witnesses', 'other_witnesses'),
        ('Time and conditions', 'time_and_conditions'), ('Location details', 'location_details'),
        ('Other stories', 'other_stories'),
    ):
        lines.append(f'| {title} | {sum(map(bool, field(key))):,} |')
    lines.extend([
        '',
        '## Mentions by field',
        '',
        'Each cell counts records with at least one matching word or phrase in that field. '
        'Columns and rows overlap. The two collections also differ in purpose and coverage. '
        'Do not add the counts or interpret them as frequencies of encounters.',
        '',
        'For example, passages can deny telepathy, mention UFOs in unrelated stories or speculate about infrasound in a follow-up. '
        '“Foot” can refer to anatomy and “following” can refer to time. A mention of a camera does not establish that a file exists. '
        'Use the prompts to invite descriptions, never to infer causes or preselect answers.',
    ])
    for title, terms in GROUPS.items():
        lines.extend([
            '', f'### {title}', '',
            '| Language | BFRO observation | BFRO also noticed | BFRO follow-up | Bobbie Short narrative |',
            '| --- | ---: | ---: | ---: | ---: |',
            '| Nonempty records | ' + ' | '.join(f'{sum(map(bool, col)):,}' for col in columns) + ' |',
        ])
        for name, pattern in terms.items():
            search = re.compile(r'\b(?:' + pattern + r')\b').search
            values = [sum(bool(search(text)) for text in col) for col in columns]
            lines.append('| ' + name + ' | ' + ' | '.join(f'{n:,}' for n in values) + ' |')
    lines.extend([
        '', '## Reproduction', '',
        'Run `python -B scripts/scan_report_details.py` from the project root with the reviewed inputs in place. '
        'Pass `--check` to compare this document without writing. The script checks both source files against their manifests, '
        'normalizes case and whitespace, and uses explicit whole-word expressions. It drops BFRO text from the investigator biography heading onward. '
        'The term scan excludes headlines, review annotations and separate location or witness fields. '
        'All book account types are included, including known retellings and disputed or fictional examples.',
        '',
        'See [the scan and complete term lists](../scripts/scan_report_details.py), '
        '[BFRO collection notes](../scripts/scrape_bfro.md) and [Bobbie Short review](bobbie-short-rebuild.md).',
    ])
    return '\n'.join(lines) + '\n'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    if parser.parse_args().check:
        if OUTPUT.read_text(encoding='utf-8') != build():
            raise SystemExit('Report capture research is stale. Run the scan without --check.')
        print('Verified', OUTPUT.name)
    else:
        OUTPUT.write_bytes(build().encode('utf-8'))
        print('Wrote', OUTPUT.name)
