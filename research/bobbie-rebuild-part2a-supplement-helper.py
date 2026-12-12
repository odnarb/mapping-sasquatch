"""Manual-review annotation helpers; no automatic incident extraction."""
import hashlib
import json
from pathlib import Path

ROOT = Path.cwd()
SOURCE = ROOT / 'data/analysis/bobbie-short-rebuild/part2a-units.json'
OUT = ROOT / 'research/bobbie-rebuild-part2a-supplement.json'
UNITS = json.loads(SOURCE.read_text(encoding='utf-8'))
BY_ID = {u['id']: u for u in UNITS}

def uid(value):
    if value.startswith('p2-'):
        return value
    page, block = value.split('.')
    return f'p2-{int(page):04d}-{int(block):03d}'

def ev(unit, quote):
    unit = uid(unit)
    assert quote in BY_ID[unit]['text'], (unit, quote)
    return {'unit': unit, 'quote': quote}

def sp(first, last=None, begin=None, end=None):
    first, last = uid(first), uid(last or first)
    result = {'start': first, 'end': last}
    if begin is not None:
        result['start_char'] = BY_ID[first]['text'].index(begin)
    if end is not None:
        result['end_char'] = BY_ID[last]['text'].index(end)
    return result

def dt(text=None, year=None, month=None, day=None, year_end=None,
       precision='unknown', qualifier=None, evidence=()):
    return dict(text=text,year=year,month=month,day=day,year_end=year_end,
                precision=precision,qualifier=qualifier,evidence=list(evidence))

def loc(text=None, country=None, state=None, county=None, locality=None, evidence=()):
    return dict(text=text,country=country,state_province=state,county=county,
                locality=locality,evidence=list(evidence))

def other(role, text, *evidence):
    return dict(role=role,text=text,evidence=list(evidence))

def L(unit,quote,state=None,locality=None,county=None,country=None):
    return loc(quote,country or ('United States' if state else None),state,county,locality,[ev(unit,quote)])

def D(unit,quote,y=None,m=None,d=None,precision='year',qualifier=None):
    return dt(quote,y,m,d,precision=precision,qualifier=qualifier,evidence=[ev(unit,quote)])

if OUT.exists():
    DATA=json.loads(OUT.read_text(encoding='utf-8'))
else:
    DATA=dict(schema_version=1,shard='part2a',reviewed_on='2026-10-08',
              source_units_sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
              review_method='Manual paragraph-by-paragraph semantic review of physical pages 199–406; image review pending until completion.',
              accounts=[],context=[dict(start=UNITS[0]['id'],end=UNITS[-1]['id'],category='general_discussion',note='Unassigned residual text: author commentary, transitions, section headings and citations; account spans take precedence.')],
              images=[],coverage=dict(read_all_text_units=False,unresolved=['Review in progress']))

def a(key,title,spans,typ='secondhand',scope='single',date=None,location=None,others=(),notes=(),related=()):
    DATA['accounts'] = [x for x in DATA['accounts'] if x['key'] != key]
    DATA['accounts'].append(dict(key=key,title=title,account_type=typ,incident_scope=scope,
        spans=spans,event_date=date or dt(),location=location or loc(),other_dates=list(others),
        notes=list(notes),related_keys=list(related)))
    OUT.write_text(json.dumps(DATA,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

def save():
    OUT.write_text(json.dumps(DATA,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(f"Saved {len(DATA['accounts'])} accounts")
