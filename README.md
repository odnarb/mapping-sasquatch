# Mapping Sasquatch

Mapping Sasquatch is an open-source community project for exploring witness accounts, checking their sources and comparing reported behavior. Search the Atlas for a place you know, select a report and follow the link to the original account.

[Explore the code](src/atlas/AtlasApp.jsx) · [Suggest a correction](https://github.com/odnarb/mapping-sasquatch/issues/new) · [Support public hosting](https://www.gofundme.com/f/help-bring-mapping-sasquatch-online-for-everyone)

The Atlas uses reviewed BFRO records. The Bobbie Short catalog keeps its own source references and links between retellings. Personal reports stay in the browser where you save them. Each collection counts its own records. Several records can describe the same event, and the precision of reported locations varies.

## Explore the map and collections

- **Atlas** opens the national map. Select a group to zoom to its first split. Reports that share a point fan out around the recorded position. Use Back to retrace a split or choose the menu for Olympic Peninsula, Ozette Lake and a shared location.
- **Patterns** charts the filtered archive by month, season, decade, time and terrain. Select a bar to narrow the results, compare regions or download a CSV. Time and terrain count matching words in the source descriptions. Several tags can match one record.
- **Field notes** pairs illustrated introductions with original accounts, investigator follow-ups, source links and related reports. Three reports have individually composed covers. Other reports share regional artwork. All illustrations are AI-generated.
- **Sources** (`/sources`) lists each collection separately, with its own record count, provenance and coverage. The three map workspaces above currently use the BFRO collection.
- **Bobbie Short** (`/bobbie-short`) searches the two books by title, location, account type, year availability and linked retellings. Copy a link to an account or download the filtered catalog as JSON. The catalog keeps the source wording for places and has no inferred map pins.
- **My reports** (`/submit-report`) guides you through your account, time and place, observations, attachments and review. Save, edit and export a personal collection in this browser.

Atlas, Patterns and Field notes share filters, selection and the map camera within the current session. Search by title, place or exact report ID. Drag across the timeline to restrict encounter years. Reset includes reports without a known year. Bookmarks stay in local browser storage.

The initial map centers on the contiguous US. Fit reports includes all matching points, including outlying locations. A cluster narrows the Atlas list while keeping nearby pins visible. Charts use the full filtered set. Density shows relative concentration at the current zoom. Counts represent published reports and can include multiple accounts of one event.

## Help the community

- **Check a source.** If a date, location or attribution looks wrong, [open an issue](https://github.com/odnarb/mapping-sasquatch/issues/new) with the public report link, the discrepancy and a source for the correction.
- **Improve the map.** Tell us where markers are difficult to select or suggest a filter that would help you compare accounts. Small pull requests are welcome.
- **Protect witnesses.** GitHub issues are public. Leave out private accounts, contact details and sensitive locations.

### Optional hosting support

[Help bring Mapping Sasquatch online for everyone](https://www.gofundme.com/f/help-bring-mapping-sasquatch-online-for-everyone). Contributions help cover hosting and map services so people can explore the collection without installing the software. You can run the project locally, check sources and contribute without donating.

## Roadmap

- Behavior profiles & visualizations
- Compare behavior across regions while accounting for differences in collection coverage
- Optional cloud backend (later)

## Local setup

Use Git and a recent Node.js LTS release with npm. A version manager such as [nvm](https://github.com/nvm-sh/nvm) is optional.

```bash
git clone https://github.com/odnarb/mapping-sasquatch
cd mapping-sasquatch
```

If the checkout still has the original state map, run `git switch codex/atlas-reports-and-source-watch` to use the [Atlas branch in PR #6](https://github.com/odnarb/mapping-sasquatch/pull/6). Once you have `src/atlas/AtlasApp.jsx`, install dependencies and start the app.

```bash
npm install
npm run dev
```

Open the URL Vite prints, usually http://localhost:5173. The two catalog indexes
are in Git. No extraction, data build or Google Maps key is required to browse them.

### Optional Google Maps setup

The Atlas uses Natural Earth outlines by default. Google Maps adds detailed road, terrain and satellite views and selected source boundaries. Both modes use the [reviewed BFRO snapshot](#reviewed-bfro-snapshot).

1. Choose a project in the [Google Cloud console](https://console.cloud.google.com/) and check that billing is enabled.
2. Enable the **Maps JavaScript API** under **APIs & Services → Library**.
3. Create a browser key under **Credentials**. Restrict it to the Maps JavaScript API and the sites you use, such as `http://localhost:5173/*`.
4. Add the key to `.env.local` in the project root and restart Vite.

```env
VITE_GOOGLE_MAPS_API_KEY=YOUR_API_KEY_HERE
```

Keep `.env.local` out of Git. Vite includes browser keys in the client build, so keep the key restrictions in place. If the map is blank, check the API, billing and allowed origin, including the port Vite printed. Add `?map=outline` to the initial URL to test without Google Maps.

### Builds and the fundraiser link

`npm run build` includes the public indexes and links to original accounts.
Local development also reads individual BFRO report files if present.
`npm run build:private` copies the full local public directory into `dist-private/`
for private testing. Keep it offline. Avoid exposing the development server to
others since it also serves local research files.

The [launch plan](docs/funding/launch-plan.md) includes the Atlas demo, draft posts
and a first-month schedule. The [fundraiser draft](docs/funding/gofundme.md)
covers the campaign story, update and share post. To enable the support button,
add the campaign URL to `.env.local` and restart Vite or rebuild the site.

```env
VITE_GOFUNDME_URL=https://www.gofundme.com/f/help-bring-mapping-sasquatch-online-for-everyone
```

## Data

### Personal reports

Only the witness narrative is required. The [report scan](docs/report-capture-research.md)
informed the optional prompts. A sound, physical sensation, emotion and visible
object can each be described independently. Timing records what the person
remembers without assigning a cause.

An explicit save writes to `mapping-sasquatch.local-reports.v1` in localStorage.
Older entries stay readable. Current records use `schemaVersion: 2` and store
original attachments in IndexedDB under `mapping-sasquatch.local-media.v1`.
The data belongs to one browser profile and origin (including the port). Anyone
using that profile can read it. Clearing site data erases the entries. Use
**Download all (JSON)** for structured data including file descriptions.
**Include originals (ZIP)** adds the media and a JSON manifest. Download large
files individually if they exceed the ZIP limit (under 4 GiB in total). Check
for identifying details such as GPS tags before sharing. Unfinished edits stay in memory
when switching sections. Local entries never enter the shared map, bookmarks,
source files or build.

### Bobbie Short catalog

With the [reviewed catalog and rebuild evidence](docs/bobbie-short-rebuild.md)
in place, run `npm run data:bobbie` and `npm run test:bobbie`. This produces
`public/bobbie-short/index.json` independently of the map build. Only metadata
and references go into the public catalog and its JSON export. The local Vite
app on loopback opens `data/Bobbie-Short-accounts-reviewed.json` for reading
and full-text search. A production build offers **Open local copy** instead.
The browser checks the selected file against the catalog's SHA-256 hash using
Web Crypto on HTTPS or localhost. It keeps the text in memory for that page.

### Reviewed BFRO snapshot

The BFRO collection in `public/bfro-reviewed/` contains **5,571 report IDs**.
The [December 12, 2026 refresh](scripts/scrape_bfro.md#incremental-refresh)
added 30 reports and updated two from the September 14 crawl. It checked
44 report pages, so older pages can still contain undetected changes.
Of the 5,571 records, 4,429 have map points and 1,142 remain searchable
without a pin, including the archived report #26767. Canadian reports use
published provinces. Dates retain their known precision and source wording.
The build never substitutes KMZ timestamps for uncertain dates.

Run these commands to rebuild and test the reviewed snapshot offline.

```bash
npm run data:build
npm run test:data
npm run test:atlas
```

Restore the local data inputs on a new checkout. Under `data/analysis/` keep
`bfro-kmz-20260914/`, `bfro-refresh/full-20260914/` (including the review
ledgers and baseline `reviewed-dataset/reports.jsonl`), and
`bfro-refresh/update-20261212/` with its cached pages and fresh KMZ.
Git ignores these files and individual BFRO transcripts. The legacy `data.tar`
alone lacks the review inputs.

The build also regenerates the time and terrain term index in `src/atlas/analysis/mentions.js`. With an existing reviewed snapshot, run `node src/atlas/analysis/build-mentions.mjs` to refresh only these tags. The source fields and literal matching rules are listed in `src/atlas/analysis/terms.js`.

The BFRO analysis export is
`data/analysis/bfro-refresh/update-20261212/reviewed-dataset/reports.jsonl`.
Its adjacent README describes date and location handling. `manifest.json`
records counts and hashes. Read JSONL one physical line at a time. The build
preserves the original sources and legacy map. The accounts remain unverified.

The data build also refreshes coverage, shared-coordinate review, and whole-corpus
consistency screening under `reviewed-dataset/analysis/`. `CORPUS-REVIEW.md`
explains the additional date decisions and remaining source limitations.
`corpus-account-groups.json` retains every report within account groups for
sensitivity analysis; those groups are not counts of unique incidents. Generic
source citations never trigger automatic merging. Contextual review is labeled
separately from automated screening of all records.

### Additional report sources and API discovery

The [source research register](docs/data-sources.md) ranks additional report
archives, witness-interview publishers, YouTube channels, X accounts and Reddit
communities. The [source activity document](docs/source-activity.md) tracks
acquisition dates separately from research checks and publisher timestamps.

The [ingestion guide](docs/ingestion.md) covers six public YouTube feeds,
including ThinkerThunker and The Whoop Project, plus the RMSO blog.
Run the watch commands to refresh recent publication links in
the **Publisher watch** section of `/sources` on localhost. Review each lead
before treating it as a report. The optional API adapters remain disabled.
Keep credentials in `.env.ingest.local` without the frontend `VITE_` prefix.
Reddit requires approval for the intended use and X reads can incur charges.

```bash
python -B scripts/ingest_sources.py
python -B scripts/ingest_sources.py --watch-youtube
python -B scripts/ingest_sources.py --watch-publishers
python -B scripts/update_source_registry.py
python -B -m unittest discover -s scripts -p test_ingest_sources.py -v
```

The first command only displays a plan. New API candidates remain separate from
the reviewed BFRO data; successful bounded polling does not establish archive
completeness.

The [Bobbie Short completeness audit](docs/bobbie-short-completeness-audit.md)
found missing passages, mixed account boundaries and incorrect attributes in
the legacy catalog. The [completed rebuild](docs/bobbie-short-rebuild.md) provides
1,006 source accounts with evidence-backed dates and places, known retelling
links, image transcriptions and separate context. Use
`data/Bobbie-Short-accounts-reviewed.json` for research; its account count is not
a count of unique verified sightings. The original 353 chunks remain preserved.

## Contributing

For a map change, include the region, filters and steps needed to reproduce the issue, along with the result you expected. Run `npm run test:atlas`, `npm run lint` and `npm run build` before submitting a pull request.

## Sources and license

The [GPL-3.0 license](LICENSE) covers the project code. Consult the original collections for attribution and reuse terms for their reports. The accounts remain unverified and interpretation is left to the reader.

## Credits

- Bigfoot Field Researchers Organization (BFRO) reports and KMZ data
- Bobbie Short, *The de facto Sasquatch* (separate research catalog)
