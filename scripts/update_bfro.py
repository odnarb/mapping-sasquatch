"""Stage an incremental BFRO refresh. Never overwrite earlier captures or app data.

Compare the current state/county directory with the last full crawl. Refresh
changed county listings, recent additions (all classes), direct international
lists and the live KMZ. Only re-fetch reports in the delta or recent postings.
A repeated run name resumes using checksummed responses, not a new snapshot.
"""
import argparse
import hashlib
import json
import re
import zipfile
from urllib.parse import urljoin
from urllib.request import Request

from compare_bfro_kmz import read_kml
from pull_bfro_full import CachedClient, ORIGIN, Page, ROOT, canonical, index_url, now, report_id, save
from scrape_bfro import MAX_BYTES, ReportUnavailable, parse_report

BASE = ROOT / 'data/analysis/bfro-refresh/full-20260914'
KMZ = ROOT / 'data/analysis/bfro-kmz-20260914'
LIVE = ORIGIN + '/app/AllReportsKMZ.aspx'
DIRECTORY = ORIGIN + '/gdb/'
RECENT = DIRECTORY + 'newadd.asp?Show=AB'


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def links(url, page):
    for href in page.links:
        try:
            yield canonical(urljoin(url, href))
        except (KeyError, ValueError):
            continue


def county_rows(url, html):
    result = {}
    for row in re.findall(r'<tr\b[^>]*>.*?</tr>', html, re.S | re.I):
        if 'show_county_reports.asp' not in row.lower():
            continue
        page = Page(row)
        for target in links(url, page):
            if '/gdb/show_county_reports.asp?' in target:
                result[target] = ' '.join(page.text.split())
    return result


def download_kmz(client, out):
    path = out / 'AllReports-live.kmz'
    record = out / 'live-download.json'
    if not record.exists():
        if not client.allowed(LIVE):
            raise RuntimeError('Live KMZ disallowed by robots.txt')
        client.pause()
        request = Request(LIVE, headers={'User-Agent': client.agent})
        with client.opener.open(request, timeout=30) as response:
            payload = response.read(MAX_BYTES + 1)
            if len(payload) > MAX_BYTES or not payload.startswith(b'PK'):
                raise ValueError('Unexpected live KMZ response')
            path.write_bytes(payload)
            save(record, {'url': LIVE, 'retrieved_at': now(), 'bytes': len(payload),
                          'sha256': checksum(payload), 'last_modified': response.headers.get('Last-Modified')})
    if checksum(path.read_bytes()) != read(record)['sha256']:
        raise ValueError('KMZ hash mismatch')
    with zipfile.ZipFile(path) as archive:
        entries = [e for e in archive.infolist() if e.filename.lower().endswith('.kml')]
        if len(entries) != 1 or entries[0].file_size > 30_000_000:
            raise ValueError('Unexpected KMZ contents')
        records, duplicates = read_kml(archive.read(entries[0]))
    if not records or duplicates:
        raise ValueError(f'Check live KMZ, found {len(records)} records, duplicates {duplicates}')
    save(out / 'fresh-reports.json', list(records.values()))
    return records


def run(out):
    if (out / 'summary.json').exists():
        raise ValueError('This capture is complete. Use a new run name for another refresh.')
    for folder in ('cache', 'reports', 'indexes'):
        (out / folder).mkdir(parents=True, exist_ok=True)
    client = CachedClient(out / 'cache', 5)
    client.load_robots()
    indexes = {}
    changed_listings, retired_listings = [], []
    old_links, new_links = set(), set()
    checkpoint = read(BASE / 'checkpoint.json')
    known = set(checkpoint['reports_done'])
    old_urls = set(checkpoint['indexes_done'])

    def fetch(url):
        result = client.page(url)
        if result['status'] != 200:
            raise ValueError(f"Check missing index {url}")
        page = Page(result['html'])
        targets = set(links(url, page))
        indexes[url] = {
            'url': url, 'provenance': result['provenance'],
            'report_ids': sorted({i for t in targets if (i := report_id(t))}),
            'index_links': sorted(t for t in targets if index_url(t)),
        }
        save(out / 'indexes' / (checksum(url.encode()) + '.json'), indexes[url])
        return result['html']

    fetch(RECENT)
    recent = set(indexes[RECENT]['report_ids'])
    if not recent:
        raise ValueError('Recent report links missing')
    fresh = download_kmz(client, out)
    old = {r['bfroReportId']: r for r in read(KMZ / 'fresh-reports.json')}
    changed_kmz = {i for i in fresh.keys() & old.keys() if fresh[i] != old[i]}
    print(f'Recent {len(recent)}, live KMZ {len(fresh)}, added {len(fresh.keys()-old.keys())}, changed {len(changed_kmz)}')
    fetch(DIRECTORY)
    states = {u for u in indexes[DIRECTORY]['index_links'] if 'state_listing.asp?' in u}
    direct = {u for u in indexes[DIRECTORY]['index_links'] if 'show_county_reports.asp?' in u}
    if not states or not direct or not {u for u in old_urls if 'state_listing.asp?' in u}.issubset(states):
        raise ValueError('Check geographic directory coverage')
    counties = set()
    for url in sorted(states):
        html = fetch(url)
        rows = county_rows(url, html)
        if set(rows) != {u for u in indexes[url]['index_links'] if 'show_county_reports.asp?' in u}:
            raise ValueError(f'County markup changed at {url}')
        old_path = BASE / 'cache' / (checksum(url.encode()) + '.json')
        previous = county_rows(url, read(old_path)['html']) if old_path.exists() else {}
        counties.update(rows)
        changed_listings.extend(u for u in rows if u not in old_urls or rows[u] != previous.get(u))
        retired_listings.extend(previous.keys() - rows.keys())
    print(f'States {len(states)}, counties {len(counties)}, changed {len(changed_listings)}, direct {len(direct)}')
    if len(changed_listings) > 250:
        raise ValueError('Unexpected number of changed counties, check markup')
    for url in sorted(direct.union(changed_listings)):
        fetch(url)
        new_links.update(indexes[url]['report_ids'])
        old_path = BASE / 'indexes' / (checksum(url.encode()) + '.json')
        if old_path.exists():
            old_links.update(item['id'] for item in read(old_path)['report_links'])
    linked = {i for entry in indexes.values() for i in entry['report_ids']}
    candidates = (linked | fresh.keys()) - known
    targets = candidates | recent | (new_links ^ old_links) | changed_kmz | (old.keys() ^ fresh.keys())
    summary = dict(checked_at=now(), baseline=BASE.name, recent=sorted(recent), indexes=len(indexes),
                   states=len(states), counties=len(counties), changed_listings=sorted(changed_listings),
                   retired_listings=sorted(retired_listings), direct=len(direct), kmz_total=len(fresh),
                   kmz_added=sorted(fresh.keys()-old.keys()), kmz_changed=sorted(changed_kmz),
                   kmz_removed=sorted(old.keys()-fresh.keys()), candidates=sorted(candidates),
                   linked_new=sorted(linked-known), targets=sorted(targets), changed=[], missing=[], parsed=[])
    save(out / 'discovery.json', summary)
    if len(targets) > 250:
        raise ValueError('Unexpected number of changed records, inspect discovery.json')
    for rid in sorted(targets):
        url = ORIGIN + '/GDB/show_report.asp?id=' + str(rid)
        page = client.page(url)
        row = dict(bfroReportId=rid, url=url, http_status=page['status'], status='unavailable',
                   discovered_in_current_indexes=rid in linked, existing=[])
        if page['status'] == 200:
            row['provenance'] = page['provenance']
            try:
                row['proposed'] = parse_report(page['html'], rid)
                row['status'] = 'parsed'
            except ReportUnavailable as error:
                row['source_unavailable_reason'] = str(error)
        if row['status'] == 'parsed':
            summary['parsed'].append(rid)
            if rid in known:
                before = read(BASE / 'reports' / f'{rid}.json').get('proposed') or {}
                if any(before.get(k) != row['proposed'].get(k) for k in ('source_fields', 'follow_up', 'sightingClass', 'title')):
                    summary['changed'].append(rid)
        else:
            summary['missing'].append(rid)
        save(out / 'reports' / f'{rid}.json', row)
    summary.update(completed_at=now(), requests_this_run=client.requests)
    save(out / 'summary.json', summary)
    print(json.dumps({k: summary[k] for k in ('candidates','kmz_added','kmz_removed','changed','missing','requests_this_run')}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-name', required=True)
    parser.add_argument('--run', action='store_true', required=True)
    args = parser.parse_args()
    if not re.fullmatch(r'update-[0-9]{8}(?:-[0-9]+)?', args.run_name):
        parser.error('Expected update-YYYYMMDD, optionally followed by -N')
    run(BASE.parent / args.run_name)
