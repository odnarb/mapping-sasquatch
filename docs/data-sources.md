# Sighting data source register

The October 8, 2026 review covered the source catalog. A December 12 follow-up checked four YouTube channels, their associated sites and X account evidence. The [December 17 review](#publisher-review) covers leads since that baseline. Start with **NAWAC's report archive and the preserved John Green database** for additional historical records.

The Bobbie Short catalog and BFRO reports have separate coverage records. The BFRO collection accounts for all targets from its September crawl and the December 12 incremental check. The check can miss edits to older pages. None of the proposed additions has been fully acquired or independently enumerated. A publisher's advertised report count does not establish archive completeness, unique encounters or accuracy.

## Tracking dates and acquisitions

The [source activity document](source-activity.md) lists every source, its status and acquisition dates, including all 45 files copied from Drive. The [machine-readable register](../config/source-registry.json) retains the detailed evidence and provenance. Refresh both from local collection records with:

```powershell
python -B scripts/update_source_registry.py
```

Dates have separate meanings:

- **Research checked:** when a source was evaluated for this register.
- **Source publication observed:** a dated item we could verify; it is not necessarily the latest item or the date of the encounter.
- **Last successful fetch:** when this project collected content. Unknown stays unknown; proposed sources have no archive scrape date.
- **Copied or built:** a local import or derived dataset update. Neither means the upstream source was refreshed.

The activity document reads subsequent feed and API run state when regenerated. All timestamps with `Z` or `+00:00` are UTC. The September 15 BFRO completion was the evening of September 14 in Denver.

## What is already acquired

| Source | Coverage and completeness | Last collection or build |
| --- | --- | --- |
| [BFRO public report crawl](https://www.bfro.net/GDB/) | 5,529 discovered index IDs plus legacy IDs produced 5,541 result records: 5,540 parsed and one unavailable report, #26767. All discovered targets accounted for; private, unlinked or later reports are outside that claim. | Collection ended September 15, 2026 at 00:07:31 UTC. |
| [BFRO incremental refresh](../scripts/scrape_bfro.md#incremental-refresh) | Recent postings, geographic listings and the KMZ identified 44 pages to check. All parsed. The check found 30 additional reports, two revised pages (#29529 and #82506) and 12 unchanged pages. | Completed December 12, 2026 at 13:14:24 UTC. |
| Reviewed BFRO analysis export and app assets | 5,571 IDs including one archived. The 4,429 mapped records comprise 4,427 approximate locations and two sites given in report text. Another 1,142 records remain searchable without a pin. Whole-corpus screening does not verify every narrative. | Built December 12, 2026 at 13:19:43 UTC. |
| [BFRO live KMZ](https://www.bfro.net/app/AllReportsKMZ.aspx) | 4,511 IDs, up from 4,483 in September. The KMZ added 28 of the 30 new reports, removed none and changed no existing geometry. Seven new timestamps disagreed with report dates. | Retrieved December 12, 2026 at 13:13:48 UTC. |
| Legacy BFRO JSON and KML | 4,396 report IDs in the old map. Preserved for comparison; upstream data revision unknown. | Original scrape unknown. |
| Bobbie Short reviewed source accounts | [Rebuilt catalog](bobbie-short-rebuild.md): 1,006 source accounts from all 563 pages, with sourced dates/places, typed traditions/disputes/fiction, 51 reviewed image resources and known retelling links. These are source accounts, not unique verified incidents. | Local rebuild after the October 8, 2026 audit; exact build time in the activity document. PDFs copied September 14, 2026; no new scrape. |
| Bobbie Short legacy extraction | Original 353 text chunks preserved. The [completeness audit](bobbie-short-completeness-audit.md) documents omissions, merged and repeated accounts, back matter and incorrect metadata. Superseded for research by the reviewed account catalog. | Original extraction date unknown. |
| [Mapping Sasquatch Drive references](source-activity.md#individual-drive-files) | 45 files, 305,351,097 bytes, with matching recorded hashes. Includes two behavior-catalog PDFs, recording booklets, audio, images, analysis PDFs and project notes. This is a reference bundle, not 45 independent sighting datasets. | Copied September 14, 2026; individual Drive modification dates in the activity appendix. |
| US state boundary files | Two local collections with 51 entries each. Geographic support data; upstream vintage and licensing provenance need confirmation. | Original acquisition unknown. |

Local evidence includes the [September crawl](../data/analysis/bfro-refresh/full-20260914/collection-summary.json), [September KMZ comparison](../data/analysis/bfro-kmz-20260914/comparison.md), [December refresh](../data/analysis/bfro-refresh/update-20261212/summary.json), [location decisions](../data/analysis/bfro-refresh/update-20261212/geometry-review.json), [reviewed manifest](../data/analysis/bfro-refresh/update-20261212/reviewed-dataset/manifest.json) and [Drive inventory](../data/references/source-inventory.json).

The tiny `AllReports.kmz` file is a network-link wrapper last modified in 2018. The latest [live payload](../data/analysis/bfro-refresh/update-20261212/live-download.json) was downloaded separately in December 2026. Its response `Last-Modified` matched the request time and cannot establish when individual reports changed.

Use the [Bobbie Short rebuild guide](bobbie-short-rebuild.md) to filter account types, chronology and repeated tellings before combining sources. Retain date precision and location uncertainty in any combined analysis. Among the 5,570 current BFRO reports, [4,917 have a usable single year and 2,654 have a day-level date](../data/analysis/bfro-refresh/update-20261212/reviewed-dataset/analysis/coverage.json). Report totals therefore vary by the question being analyzed.

## Additional datasets and report archives

All entries below are researched candidates, with **no project archive scrape yet**. “Unknown” means no dependable source update was established. P1 is the proposed first acquisition group, P2 follows it, and P3 is a watchlist.

| Source | Value and scope | Completeness and observed freshness |
| --- | --- | --- |
| **P1 [NAWAC encounter reports](https://reports.woodape.org/data/)** | Stable case IDs, narrative, dates, locations, coordinates and investigator observations. Strongest next report archive. | Public table appears enumerable; count not audited. [Case 26080601](https://reports.woodape.org/data/?action=details&case=26080601) describes an August 2026 event, not a verified publication date. |
| **P1 [John Green preserved export](https://github.com/jameskbride/sasquatch-data-json)** | Historical relational database, MDB, CSV and JSON, including incidents, creatures and footprint relationships. | Maintainer says it reproduces the original database; completeness, record count and data revision need validation. Pin a commit and preserve original tables. |
| **P1 [OregonBigfoot](https://oregonbigfoot.com/database.php)** | Regional narratives with nationwide state/county navigation and emphasis on the Pacific Northwest. | Publisher displays 1,465 reports; not enumerated. [Recent-report page](https://oregonbigfoot.com/recent.php) currently unavailable; report update date unknown. |
| **P1 [Kentucky Bigfoot](https://www.kentuckybigfoot.com/new_reports.htm)** | Witness accounts and regional investigation notes. Backfill public HTML and follow new witness interviews. | Site directs new reports to YouTube. Historical [map tally](https://kentuckybigfoot.com/sightings_map.htm) includes confidential and BFRO records, so it is not a public archive count. Publication freshness unknown. |
| **P2 [Alberta Sasquatch originals](https://sasquatchalberta.com/reports/aso-report-067-visual-encounter-west-of-pigeon-lake/)** | ASO-numbered Canadian witness reports. Keep original reports separate from its syndicated section. | Latest report publication observed December 14, 2020; 2026 organization announcements do not establish report freshness. Complete public count unknown. |
| **P2 [Pennsylvania Bigfoot Society](https://www.pabigfoot.com/archived-sightings.html)** | County narratives, investigation history and some attached reports. | Incomplete fields/follow-up; direct fetch returned 403. Access validation needed. Latest report publication unknown. |
| **P2 [Australian Yowie Research](https://www.yowiehunters.com.au/)** | State-organized Australian reports and linked witness interviews; useful separate international collection. | Publisher accepts reports; public archive completeness and latest release unknown. Written permission requirements apply to publisher material. |
| **P2 [Mangani mapping project mirror](https://sasquatchalberta.com/downloads/bigfoot-reports-comprehensive-mapping-project/)** | Historical source crosswalk, with roughly 7,713 placemarks advertised in geospatial formats. | Explicitly incomplete and heavily overlapping. Mirror article January 25, 2018; embedded history through June 2012. Download payload/version unverified. |
| **P2 [BigfootMap](https://www.bigfootmap.com/)** | Potential export or partnership for original submissions and source crosswalks. | [Developer advertises](https://apps.apple.com/us/app/bigfootmap/id1580896621?platform=ipad) 16,000+ encounters and paid export. High aggregation overlap; no verified unique count, export schema or data revision. Confirm terms before buying. |
| **P3 [YowieSightings.com](https://yowiesightings.com/state-reports.html)** | Historical and directly submitted Australian reports. Distinct from AYR. | Publisher explicitly describes its public archive as a small part of the collection. Latest publication unknown. |

No open bulk redistribution license was established for these collections. Capture original source IDs and rights information with any import. **NAWAC already contains a report citing BFRO #81308**; archive membership is not evidence of an independent incident.

Detailed fields, access observations and supporting links: [dataset research](../research/datasets-research.json).

## Websites and podcasts publishing actual reports

These are useful because they expose witness narratives, interviews or submitted report forms. Each needs item-level filtering; a general update, expedition advertisement or repeated video should not become a new sighting.

| Source | Report example and useful content | Publication observed and collection route |
| --- | --- | --- |
| **[Bigfoot Society](https://www.bigfootsocietypodcast.com/)** | [Shawnee National Forest interview](https://www.bigfootsocietypodcast.com/filmmakers-recorded-strange-howls-in-shawnee-national-forest/) has a full timestamped WEBVTT transcript in the publisher page. Strongest text-extraction pilot. | October 7, 2026. Publisher episode index/text; canonical RSS unresolved. Transcript availability is not established for every episode. |
| **[Sasquatch Chronicles](https://sasquatchchronicles.com/)** | [Listener-written Louisiana account](https://sasquatchchronicles.com/the-screams-and-two-lights-appeared/). Original letters and witness episodes mixed with outside-video reposts. | October 6, 2026. Candidate [blog feed](https://sasquatchchronicles.com/feed/) and public podcast; feed content still needs validation. Membership archive excluded. |
| **[RMSO blog](https://rmsobigfoot.blogspot.com/)** | [Huron Forest witness account and sketch](https://rmsobigfoot.blogspot.com/2026/09/encounter-with-huron-forest-sasquatch.html?m=0) published September 24, 2026 describes a November 13, 1993 encounter. The [publisher site](https://www.rockymountainsasquatch.com/), [blog index](https://www.rockymountainsasquatch.com/blog.html) and [map](https://www.rockymountainsasquatch.com/sightings-map.html) can repeat material. | December 12 baseline of 25 recent [Atom links](https://rmsobigfoot.blogspot.com/feeds/posts/default). Check each for direct submissions and reposts. The website and map have no archive import. |
| **[Subarctic Alaska Sasquatch](https://subarcticalaskasasquatch.com/)** | [Denali Highway report 320](https://subarcticalaskasasquatch.com/320-denali-highway-route-turns-retreat-bikes) links the [corresponding video](https://www.youtube.com/watch?v=i9CAbMr2dyk). Use the number and video ID to recognize the same account across the [map](https://subarcticalaskasasquatch.com/map), summaries and channel. | The homepage still led with #322 on December 17. Manual check only. No archive import. |
| **[PNW Bigfoot Search](https://www.pnwbigfootsearch.com/reports)** | [Submitted report with structured fields](https://www.pnwbigfootsearch.com/post/hairy-biped-sighting-near-vernonia-or-2021). Report title and URL disagree about location; preserve that conflict for review. | Index item dated September 24, 2026 observed. [Wix feed](https://www.pnwbigfootsearch.com/blog-feed.xml); advertised 270+ incidents is not verified public coverage. |
| **[My Bigfoot Sighting](https://www.spreaker.com/podcast/my-bigfoot-sighting--5101987)** | [Episode 200](https://podcasts.apple.com/us/podcast/i-saw-a-bigfoot-in-my-backyard-in-2018-my-bigfoot/id1589077549?i=1000744834098) recounts a claimed 2018 backyard encounter. First-person witness format. | 2026 activity observed; latest exact date unknown. [Public episode feed](https://www.spreaker.com/show/5101987/episodes/feed); publisher permission for transcript/audio analysis. |
| **[Bigfoot and Beyond](https://www.bigfootandbeyondpodcast.com/)** | [Episode 374](https://www.spreaker.com/episode/ep-374-sara-returns-to-the-marble-mountains--72818392) revisits a witness and repeats an earlier interview. Useful explicit duplicate test. | July 6, 2026 example. Filter witness episodes from general discussion; canonical feed unresolved. |

A feed typically covers only recent publications. Check date range, paging and unavailable items before backfilling. The December RMSO Atom check succeeded. PNW and My Bigfoot Sighting still need parser checks. See the [YouTube and website research](../research/youtube-web-research.json).

## YouTube channels for witness-report discovery

Six public Atom feeds are enabled for recent links. The December 12 baseline covered four channels. On December 29 UTC, [ThinkerThunker and The Whoop Project](ingestion.md#thinkerthunker) added 15 links each. No channel archive, video or transcript was downloaded. Publication timestamps describe uploads. Encounter dates must come from the account itself. The other five channels remain disabled.

| Channel | Why include it | Identity and coverage |
| --- | --- | --- |
| **[Bigfoot Society](https://www.youtube.com/@BigfootSociety)** | Frequent witness interviews; matching publisher transcripts make follow-up feasible. | Handle `BigfootSociety`; resolve channel ID with API. October 7, 2026 publisher episode matched to an embedded video. Reruns/shorts overlap full episodes. |
| **[Sasquatch Chronicles official](https://www.youtube.com/channel/UCKaj8rccZ9n6d0dPgHsZmBg)** | Public witness interviews and podcast editions. | `UCKaj8rccZ9n6d0dPgHsZmBg`. Publisher warns of pirate channels. Public YouTube excludes membership material; latest upload unknown. |
| **[SASQUATCH THEORY](https://www.youtube.com/@SASQUATCHTHEORY)** | Direct witness interviews and field visits. | `UCxoEnj_MmdmaZn39_lYQMfQ`. October 2026 podcast example describes a November 2019 event. Not every upload is a sighting report. |
| **[My Bigfoot Sighting](https://www.youtube.com/@MyBigfootSighting)** | Extended first-person accounts. | Handle `MyBigfootSighting`; resolve ID with API. Episode number joins podcast versions; one episode can describe multiple encounters. Latest upload unknown. |
| **[Yowiehunters Witness Reports](https://www.youtube.com/channel/UCJc4xuqi8BHCOm_PxIhP66Q)** | Numbered Australian witness interviews complement AYR text. | `UCJc4xuqi8BHCOm_PxIhP66Q`. Sample podcast publication August 1, 2022 is not proof of current channel activity. Written content-use permission required. |
| **[Rocky Mountain Sasquatch](https://www.youtube.com/channel/UCb2B7zBcor24wwAIhEFAUpQ)** | [Wasatch family picnic account](https://www.youtube.com/watch?v=4ZN25otXmdc). Look for the original witness narrative and cross-check the blog and BFRO. | `@RMSObigfoot` - Atom enabled. Match compilations to original reports. |
| **[Cabin in the Woods](https://www.youtube.com/channel/UCEHibL-s83HaKEwrCvljTrw)** | Robert Maxwell discusses [unusual lights and infrasound](https://www.youtube.com/watch?v=5JVBcYwTdUY). Distinguish witness descriptions from interpretations by a host. | `@cabininthewoods517` - Atom enabled. Separate interviews from discussion, trips and [appearances on other channels](https://www.youtube.com/watch?v=Q9mprgsbMiw). |
| **[Base Camp Chris](https://www.youtube.com/channel/UC9d3IC4jpy9NmdISrwjIX0g)** | [Minnesota account](https://www.youtube.com/watch?v=AEkgWqiOEf0) narrates a June 2012 event. El Dorado National Forest is the filming location. | `@basecampchris` - Atom enabled. Filter unrelated campfire stories and preserve secondhand attribution. |
| **[Subarctic Alaska Sasquatch](https://www.youtube.com/channel/UCcCU9zeM05A1pLz3DxQPIWw)** | Fred Roehl presents Alaska accounts. [Report 320](https://www.youtube.com/watch?v=i9CAbMr2dyk) was published November 30, 2026 and has a matching publisher summary. | `@subarcticalaskasasquatch` - Atom enabled. Link matching report numbers across the site and channel before counting encounters. |
| **[ThinkerThunker](https://www.youtube.com/@ThinkerThunker)** | Compare [footage updates](https://www.youtube.com/watch?v=9_KeZkU73ZM) with original accounts and corrections. | Atom enabled. Check the [newsletter archive](https://thethinkerthunker.substack.com/archive) for overlap. |
| **[The Whoop Project](https://www.youtube.com/@TheWhoopProject)** | [Reported howls in Pennsylvania](https://www.youtube.com/watch?v=m7PpAWiuw80) illustrate the sound submissions. A recording’s source remains an open question. | Atom enabled. [ThinkerThunker links both channels](https://linktr.ee/thinkerthunker). Trace repeated audio to its original source. |

The review did not establish independent report websites for Cabin in the Woods or Base Camp Chris. Kentucky Bigfoot's [new reports page](https://www.kentuckybigfoot.com/new_reports.htm) is another channel lead pending identity verification.

## Publisher review

**December 17, 2026 at 17:40 UTC.** All five [feeds active at the time](ingestion.md#watch-the-publishers) returned their previous newest ID. That poll surfaced one new blog post and no new videos. The windows cover 15 recent uploads per channel and 25 blog posts. Older items, edits and deletions can escape detection. See [source activity](source-activity.md) for the latest fetch times.

These are review decisions since the December 12 baseline. Dates below are **publication dates**. Only the written Chico article was read in detail. The other publisher leads rely on public metadata, with comparisons to local accounts. No dates, coordinates or new sightings have been added to the collections.

| Published | Lead | Decision and next check |
| --- | --- | --- |
| Dec 17 | [RMSO, sisters and a barn](https://rmsobigfoot.blogspot.com/2026/12/my-older-sister-dragged-me-away-from.html) | **Check for a retelling first.** The title and description suggest a sibling intervention and a family barn. Compare the sequence, setting and witness roles with [BFRO #821](https://www.bfro.net/GDB/show_report.asp?id=821) and the two already linked Bobbie Short tellings in part 2, PDF pages 190–191 and 364. Shared details alone cannot establish a match. |
| Dec 15–16 | [RMSO, Chico](https://rmsobigfoot.blogspot.com/2026/12/a-huge-chico-sasquatch-curls-its-lips.html) and [the next day's video](https://www.youtube.com/watch?v=vzrk7ZZ600U) | **One likely cross-post.** The written exchange places the car account outside Chico on old Highway 32. Check the opening video segment against the letter before counting it separately. Do not assign the hillside or road as a point. |
| Dec 15 | Shasta County campsite, second account in the same [RMSO letter](https://rmsobigfoot.blogspot.com/2026/12/a-huge-chico-sasquatch-curls-its-lips.html) | **Review separately.** The writer switches to an archery trip near Burney. Keep the reported sound, chest sensation and tent contact together. The sensation does not establish an acoustic frequency. Trace any earlier telling before inclusion. |
| Dec 13 | [Base Camp Chris, Montana segment](https://www.youtube.com/watch?v=oAYg7suLxGI&t=186s) | **Find the original account.** The Big Hole Valley description mentions a canid accompanying a figure. A keyword check of the two local collections found no clear match. Verify attribution and location wording before use. |

### Likely repeats and context

- The [Utah segment](https://www.youtube.com/watch?v=oAYg7suLxGI&t=689s) of the same compilation closely matches [BFRO #12884](https://www.bfro.net/GDB/show_report.asp?id=12884) on the six-person seismic crew, winter setting and helicopter extraction. Hold as a probable retelling.
- Compare [RMSO’s aerial follow-up](https://www.youtube.com/watch?v=eFsVVGjuo6o) with the [earlier logging account](https://www.youtube.com/watch?v=E0is8rPNwrE). A return trip alone adds no independent witness.
- Cabin in the Woods clips point back to longer episodes on [camp observations](https://www.youtube.com/watch?v=uqnh4rUgZZA), [lights](https://www.youtube.com/watch?v=tQ_wVibTdVI) and [fear](https://www.youtube.com/watch?v=y0XC2zUZQOk). Keep those details with the parent account if the connection is established. A clip alone cannot establish a new sighting.

## X accounts and Reddit communities

**X and Reddit API ingestion remain disabled.** Six X handles have publisher links. RMSO has a historical link. Current ownership, posting activity and report yield need verification before any paid reads. No publisher-linked X account was verified for Cabin in the Woods, Base Camp Chris or Subarctic Alaska Sasquatch.

| Source | Recommended use | Evidence and limitations |
| --- | --- | --- |
| [@BFRO_Updates](https://x.com/BFRO_Updates) | BFRO announcements and report links. | [BFRO identifies the account](https://www.bfro.net/news/townhall_sponsoring.asp). Usually duplicates the existing BFRO source; direct BFRO discovery is preferable. |
| [@MattMoneymaker1](https://x.com/MattMoneymaker1) | Possible first notices, clusters and report corrections. | [BFRO links the account](https://www.bfro.net/news/ohio_deerasic2.asp). Enable only if sampling adds information beyond BFRO Updates. |
| [@sasquatchchron](https://x.com/sasquatchchron) | New listener letters and interview alerts. | [Publisher identity link](https://sasquatchchronicles.com/about/). Canonical report belongs to the website or episode. |
| [@bigfoot_society](https://x.com/bigfoot_society) | Witness episode alerts. | [Publisher identity link](https://www.bigfootsocietypodcast.com/we-found-sasquatch-on-sauvie-island/). Podcast, X and YouTube versions may all describe one account. |
| [@ThomasMarcumTCC](https://x.com/ThomasMarcumTCC) | Lower-priority investigation watchlist. | [Official team page](https://www.thecryptocrew.com/p/tcc-team.html?m=0) verifies handle. Mixed paranormal content; current report yield unverified. |
| [@ThinkerThunker](https://x.com/ThinkerThunker) | Public search for updates, corrections and original links. | The [main channel](https://www.youtube.com/@ThinkerThunker) links the handle. Timeline activity remains unverified. Check both channels for repeats. |
| [@RMSOBigfoot](https://x.com/RMSOBigfoot) | Provisional. Prefer the publisher blog. | An [April 2018 publisher post](https://rmsobigfoot.blogspot.com/2018/04/) linked this handle and its YouTube channel. That historical link and a [secondary embedded post](https://anomalien.com/strange-bipedal-humanoid-photographed-in-canyon-on-navajo-nation/) leave current ownership unconfirmed. |
| [r/bigfoot](https://www.reddit.com/r/bigfoot/) | Firsthand submissions and witness follow-up after access approval. | [July 12, 2026 first-person account](https://www.reddit.com/r/bigfoot/comments/1uu92xl/as_it_happened/). Mixed art, discussion and reposts; no complete historical catalog. |
| [r/bigfootsightings](https://www.reddit.com/r/bigfootsightings/) | Secondary report and correction queue after access approval. | [August 20, 2026 post](https://www.reddit.com/r/bigfootsightings/comments/1vtlls0/i_made_a_video_about_a_bfro_report_from_1997/) disputes BFRO #8429's state assignment. It is a review lead, not an accepted correction or new encounter. |

Detailed identity evidence, report examples and API sources: [social research](../research/social-research.json).

## Deferred and discovery-only sources

- **[GCBRO](https://www.gcbro.com/):** historical report archive worth preserving, but usable live/archive access was not established. Revisit availability before ingestion.
- **[Sasquatch Data Project](https://www.sasquatchdataproject.com/the-dataset):** full data availability and licensing need resolution; public page describes a partial snapshot and an AI/LLM restriction. Prefer original BFRO and NAWAC inputs for this project.
- **[Sasquatch Information Society](https://bigfootinfo.org/search-sightings/):** defer until report provenance is established. Repeated generic summaries and city-like coordinates warrant validation, not an assumption of authenticity or fabrication.
- **[Phantoms & Monsters](https://phantomsandmonsters.com/):** possible eyewitness leads, but mixed paranormal topics and article-access verification remain unresolved. October 3, 2026 activity is not a verified Sasquatch report date.
- **[Squatchable](https://squatchable.com/):** link discovery to underlying videos/reports. Summaries add no independent corroboration.

## Long-term ingestion approach

The six YouTube feeds and the RMSO blog use public Atom endpoints with no credentials. For API access, keep keys and OAuth tokens server-side and out of the map application. A Reddit login alone does not establish approved research access.

| Platform | Access and practical route | Limits affecting this project |
| --- | --- | --- |
| YouTube | Use recent Atom links for discovery. For uploads playlists, enable Data API v3 with a restricted server-side key. | [Channels](https://developers.google.com/youtube/v3/docs/channels/list) and [playlist pages](https://developers.google.com/youtube/v3/docs/playlistItems/list) each cost one unit. Caption downloads [require editing permission](https://developers.google.com/youtube/v3/docs/captions/download). Use publisher-supplied transcripts for permitted text analysis. |
| X | Developer application with bearer token; sample an allowlist before turning on daily polling. | Current [pay-per-use pricing](https://docs.x.com/x-api/getting-started/pricing): $0.005 per returned post, $0.010 per user read. 1,000 post reads is about $5 before other reads/taxes. Configure console spending controls as well as per-run caps. |
| Reddit | Apply for the relevant API/research access, then use approved OAuth scopes and a descriptive User-Agent. | The [Responsible Builder Policy](https://support.reddithelp.com/hc/en-us/articles/42728983564564-Responsible-Builder-Policy), updated October 5, 2026, requires explicit approval and routes research through Reddit for Researchers. Keep collection disabled until authorized for this use. |
| Publisher websites and RSS | Validate feeds, robots/terms and source ownership; request a structured export or permission for durable text analysis where needed. | Start with daily feed checks and slow, conditional page requests. Preserve canonical IDs and distinguish original narratives, transcripts and editorial retellings. |

YouTube API data should remain in separate per-publisher discovery caches. Its [developer policies](https://developers.google.com/youtube/terms/developer-policies) restrict cross-owner aggregation and audiovisual downloads, and require ordinary retained API metadata to be refreshed or deleted within 30 days. Separate website/publisher rights are needed for the durable report corpus. X and Reddit require deletion-aware storage; a local cache expiry alone does not satisfy every downstream removal duty. [X policy](https://docs.x.com/developer-terms/policy), [Reddit API wiki](https://support.reddithelp.com/hc/en-us/articles/16160319875092-Reddit-Data-API-Wiki).

See the [ingestion guide](ingestion.md) for local feed checks, configuration, retention and tests. The public feeds cover a recent window. Establishing historical completeness requires archive backfill and gap recovery.

## Turning discovered items into analysis data

Store four separate identities: **publisher item, witness report, claimed encounter, and cross-source match**. An episode can contain several encounters, and several episodes can repeat one account. Start each new item in a review queue rather than adding a map marker automatically.

For each accepted report, preserve the original source and item ID; publication, submission and encounter dates separately; encounter-date precision; location wording and uncertainty; firsthand/secondhand/repost status; extraction version; supporting text and source rights; related BFRO or other report IDs; and review decision. Avoid collecting unnecessary witness identifiers.

Do not assign coordinates from a video title, witness's home, account location or nearest town. Keep an unresolved location unresolved. Use explicit shared IDs first for duplicate candidates, then encounter date, place and narrative evidence. Review matches before counting independent events.

## Recommended acquisition order

1. **Use the repaired coverage.** Filter account types and retellings in the rebuilt Bobbie Short catalog. Check for shared accounts across sources before pooling any records with the updated BFRO collection.
2. **Acquire independent archives:** pilot NAWAC and John Green, then OregonBigfoot/Kentucky. Record advertised counts versus enumerated and successfully parsed counts.
3. **Pilot ongoing witness reports:** Bigfoot Society publisher text, Sasquatch Chronicles letters, PNW and RMSO direct submissions. Measure how many genuinely new, usable reports each adds.
4. **Assess recent feeds.** Review the enabled YouTube channels and RMSO blog. Measure the fraction of new, traceable reports and the frequency of repeats. Use X only for additional alerts or corrections and Reddit only after approval.
5. **Expand geography:** ASO originals and AYR with separate provenance and terminology. Use aggregate maps for source recovery and overlap checks.

For every archive, record the oldest/newest covered item, expected/discovered/fetched/failed counts, exclusions, pagination coverage, duplicate candidates and missing fields. “All public items in this dated snapshot” is a testable completeness claim; “all sightings” is not.
