# BFRO refresh script

## Incremental refresh

The current BFRO snapshot combines the September 14, 2026 full crawl with a December 12 incremental check. To reproduce it from saved inputs, use the [offline build](#review-and-offline-build). The commands below make a **new capture** for review.

From the repository root, set `$run` to a fresh date-based name. Append `-2`, `-3` and so on for another capture on the same day.

```powershell
$run = 'update-' + (Get-Date -Format 'yyyyMMdd')
python -B -u scripts/update_bfro.py --run --run-name $run
node scripts/check_bfro_update_geometry.mjs $run
```

The Python command checks robots.txt and sends one request at a time with a ceiling of five per second, honoring longer published delays. It compares [recent additions](https://www.bfro.net/GDB/newadd.asp?Show=AB), the [geographic directory](https://www.bfro.net/GDB/) and the [live KMZ](https://www.bfro.net/app/AllReportsKMZ.aspx) with `data/analysis/bfro-refresh/full-20260914/` and `data/analysis/bfro-kmz-20260914/`. It checks state pages, follows changed county rows and direct listings, and fetches recent reports plus IDs flagged by listing or KMZ differences.

The capture under `data/analysis/bfro-refresh/<run>/` includes source pages, checksums, parsed records, the KMZ and a `summary.json`. Reusing an interrupted run name resumes from cached responses. A completed run name is protected against reuse. The script stops if more than 250 county rows change or more than 250 reports require fetching. Review those differences before proceeding.

Each run still compares with **September**, so a future capture will include previously reviewed additions. Recent postings cover a moving window. Older page edits and changes that leave listing summaries and the KMZ unchanged can escape detection. Use a new full crawl when every historical report needs rechecking.

### December 12 results

The refresh read 93 index pages, including 49 state pages covering 1,603 county rows, 26 changed county listings and 16 direct listings. It parsed all 44 selected report pages. Of these, 30 were new, two revised (#29529 and #82506) and 12 unchanged. Report #84807 was absent from recent postings but appeared in the geographic listings and KMZ. Reports #78406 and #84879 were absent from the KMZ. All prior date and map decisions survived the rebuild.

Of the 30 new records, 25 use approximate KMZ points and one uses a site described by the investigator (#78406). Five have usable boundaries. Four stay searchable without a point because of private land (#79580), an observer position (#82711), a parking location (#84879) or an uncertain campsite (#84880). Seven KMZ dates conflicted with the reports. The review used the supported report precision, including October 1974 for #84822. Report #84698 covers two incidents and has no single date.

### Review and offline build

The Node command above runs offline and writes `geometry-review.json`. New or changed evidence requires review and can produce a nonzero exit. Check `summary.json` for missing pages, revisions, retired listings and KMZ changes. Read the report text and follow-ups alongside the map evidence. Check the pending IDs and any changed existing geometry before accepting coordinates. The capture and geometry check leave the app unchanged.

The build is pinned to `update-20261212`. To promote another capture, review the ID sets, source hashes and date decisions in `scripts/bfro_snapshot.py`, the location decisions in `scripts/check_bfro_update_geometry.mjs`, and the baseline checks in the build, publication and test scripts. Update the run references in `package.json` and the source registry generator. Running the build alone reproduces the pinned version.

Restore the [saved inputs](../README.md#reviewed-bfro-snapshot) and installed project dependencies, then run the following offline.

```powershell
npm run data:build
npm run test:data
npm run test:atlas
python -B scripts/update_source_registry.py
python -B scripts/update_source_registry.py --check
```

The build checks the sources against the September review ledgers and export. It writes `reviewed-dataset/reports.jsonl` and analysis files under the update directory, validates the staged `browser/` files, then publishes changed details and switches the index in `public/bfro-reviewed/`. The previous index and replaced reports are backed up under `browser-before/` when promoting from September. The last build step refreshes the time and terrain tags.

## Historical sample

`scrape_bfro.py` has completed an authorized one-report live test for report 637 and its county listing.
Python 3.11+ is sufficient; no new packages or API keys are required.

### What the sample does

1. Loads existing report IDs from `data/BFRO-reports-states-map.json`.
2. Reads BFRO's robots.txt before requesting reports. A confirmed 404 is recorded as an absent robots file; other failures, denied paths, access challenges, and rate limits stop the run. It does not bypass access controls.
3. Requests reports sequentially, at least five seconds apart, respecting larger published crawl delays. Default: ten reports. No automatic retries.
4. Saves original response HTML with retrieval time, source URL, and SHA-256 checksum. Responses are limited to 5 MB and requests time out after 30 seconds.
5. Extracts report class and structured `span.field` values: year, season, month, date, state/province/country, county, location details, nearest town/road, observations, and conditions. Missing published fields are recorded explicitly. Mismatched IDs or unrecognized field markup still fail rather than inventing values.
6. Writes separate proposed records alongside their existing records. Flags changed state/class and duplicate IDs. A missing report is logged, not deleted.

All outputs go in a fresh timestamped `data/analysis/bfro-refresh/` folder.
There is no code path that writes to the app's existing dataset or applies updates.
`summary.json` records selected IDs, completion/errors, input checksum, and truncation.

### Location accuracy

This is a source refresh and comparison tool, not an automatic coordinate repair.
It preserves source descriptions and marks proposed coordinates as unverified (`position: null`). Existing coordinates stay in the comparison record. It does not geocode town centers, infer an exact date/time, or interpret arbitrary numbers in narrative text as coordinates. Explicit source coordinates and any associated uncertainty need separate review before map integration.

Two local implementation choices deserve investigation:

- `extract-BFRO-KML-data.js` reads report-folder `LookAt` camera coordinates and omits the KML's location boundary polygons. The relationship between these camera centers and report locations must be checked.
- `tag-bfro-reports-with-states.js` assigns unmatched points to the nearest state centroid. This can mislabel out-of-country or otherwise unmatched points.

Neither observation establishes how many current records are wrong. Published BFRO metadata is the source being compared; scraping alone does not independently verify a reported encounter.

### Example commands

Start with a small sample:

```powershell
python scripts/scrape_bfro.py --run --ids 637,2917 --limit 2
```

Refresh up to ten existing reports:

```powershell
python scripts/scrape_bfro.py --run --limit 10
```

Optional discovery follows only geographical state/county index links on BFRO:

```powershell
python scripts/scrape_bfro.py --run --discover --max-index-pages 10 --limit 10
```

Discovery is bounded and may be incomplete; summary flags show whether pages or reports were truncated. IDs are processed numerically, so a small discovery run may not fetch newly discovered reports. All discovered IDs are recorded for a subsequent explicit `--ids` run. Increase limits deliberately after reviewing the sample. At five seconds per request, 1,000 reports take at least about 83 minutes plus response time and index requests.

The live test confirmed robots.txt returns HTTP 404. That response is now recorded in `robots-status.json`; five-second pacing remains in effect. Discovery now recognizes the observed `show_county_reports.asp` URL pattern. Use `--listing-url` to capture a known county listing alongside a selected report.

### Sample validation status

The authorized sample on 2026-09-14 successfully fetched and parsed report 637 and its Cordova-McCarthy listing. Extracted date, class, location fields, witness narrative, and investigator follow-up were inspected against the page. Original HTML and source metadata are saved under `data/analysis/bfro-refresh/20260914T233102643297Z/`. Broader HTML variants and full discovery have not been validated. No application data was changed.

## Full pull (authorized 2026-09-14)

The resumable runner is `scripts/pull_bfro_full.py`. The user requested a maximum of **five requests per second** after the initial throttle proposal. It runs one HTTP request at a time, spaces request starts by at least 0.2 seconds plus a small random delay, and honors any longer robots.txt crawl delay or request-rate interval. A slow response lowers throughput. An identifiable research User-Agent is used for this runner.

```powershell
python -B -u scripts/pull_bfro_full.py --run --rps 5 --run-name full-20260914
```

The worker discovers geographic and recent-addition pages linked from the main BFRO index. County requests explicitly select `show=AB`, the observed option for classes A, B, and C. It then downloads the union of discovered report IDs and the 4,396 IDs in the input snapshot. It follows report links rather than enumerating arbitrary numeric IDs. It saves international listings too; media articles are retained as links in index snapshots but their separate article pages and media binaries are outside this report pull.

The active run directory is `data/analysis/bfro-refresh/full-20260914/`:

- `status.json`: compact, continuously updated progress and any stopping error.
- `checkpoint.json`: completed IDs and remaining discovery queue for resume.
- `input.json`: original local dataset snapshot.
- `cache/`: raw response HTML, checksums, source URLs, retrieval timestamps, and cached HTTP 404/410 results.
- `indexes/`: readable high-level listings with report and geographic links.
- `reports/`: parsed report details, original records, and review flags.
- `worker.log` and `worker-error.log`: background process logs.

After completion, `scripts/summarize_bfro_pull.py full-20260914` checks result coverage and raw-report SHA-256 hashes, then creates `reports.jsonl` for analysis and `collection-summary.json` with counts and review items. A waiting local process was started to run that step automatically after the current worker finishes successfully. If the computer or waiting process exits, run that command manually after resuming and completing the pull. The summary command refuses to package an unfinished run.

HTTP 403/429, other non-missing HTTP errors, access challenges, and network failures stop the run. No automatic retries or parallel requests occur. Missing reports are recorded. A page the parser cannot interpret is saved as `needs_parser_review`, with its original HTML retained; other reports continue. Completion may therefore include unresolved review items. The geographic crawl has a 10,000-page safety limit; hitting it stops with an incomplete status rather than claiming completeness.

To stop gracefully, create a file named `STOP` in the run directory. To resume, remove that file and rerun the exact command above. Resume verifies cached response checksums and skips completed work; it is not a new refresh of already-fetched pages. A process-held lock prevents two workers using the same run directory. The worker runs while the computer is awake; after an interrupted process, use the resume command. `status.json` records the worker PID because a hard process termination can leave the last status as `running`.

Offline validation:

```powershell
python -B -m unittest discover -s scripts -p test_bfro_pull.py -v
```

Eleven offline tests cover source-host scope, all-class listing selection, rate limiting, longer crawl delays, stop handling, cache reuse and corruption detection, transient Windows file locks, distinguishing access-challenge headings from witness prose, structured versus narrative labels, named-investigator follow-ups, missing published fields, soft-not-found responses, and the previously fetched live sample. Local atomic-write retries do not repeat any web requests.

The worker was resumed after a false positive on report 3200: the phrase "just a moment" occurred in ordinary witness prose. Challenge detection now checks page titles/headings and challenge-platform markup. The completion helper was restarted for the resumed worker and will also refresh the offline KMZ comparison after the pull finishes.

## Completed pull and parser v2

All 5,541 requested pages were fetched. Offline reprocessing with parser v2 classified 5,540 as parsed and one (26767) as explicitly unavailable in its HTML, despite HTTP 200. This corrects the initial summary's claim of no unavailable source pages. The 53 original parser-review cases are resolved; 47 available records still have genuine source-field gaps (46 observation fields, one year).

The v2 parser recognizes actual field markup, so repeated labels inside testimony do not split fields. It recognizes investigator follow-ups with and without a named investigator; 4,654 follow-ups are extracted, compared with 1,068 previously. Named follow-ups no longer leak into environment descriptions. Report wording and missing-field status are retained without inferring replacement values.

Commands for offline processing (no website requests):

```powershell
python -B scripts/reparse_bfro_pull.py full-20260914
python -B scripts/summarize_bfro_pull.py full-20260914
python -B scripts/compare_bfro_kmz.py
python -B scripts/build_bfro_review_queue.py
```

The reparse script stages all records and verifies raw source hashes before promoting derived results. The original parsed records and summaries are preserved under `revisions/parser-v1/`; applying the same version again leaves its audit intact. See `reparse-audit.json`, `review-queue.json`, and `NEXT-STEPS.md` in the run folder. These historical parser commands leave the app untouched. The [offline build](#review-and-offline-build) publishes the reviewed assets.
