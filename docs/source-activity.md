# Data source activity

Acquisition dates and known source updates for the sightings source register. Research verification is separate from ingestion; sampled publication dates are retained in the register and are not treated as latest updates.

[Source assessment and ingestion plan](data-sources.md) · [Machine-readable register](../config/source-registry.json)

Most recent research check was **2026-12-29**. Refresh from local provenance with `python scripts/update_source_registry.py`. Use `--check` to verify generated files without writing.

Timestamps are shown to minute precision in UTC; full values remain in the register. Day-only dates indicate the precision recorded by the source. **Unknown** means no reliable update date. **Not collected** means no successful ingestion is recorded. Upstream checked records the research check, not the local inventory audit. Derived outputs are not separate acquisitions.

## Acquired datasets and reference bundle

| Source | Upstream checked | Source update | Last successful fetch | Status |
| --- | --- | --- | --- | --- |
| [Legacy BFRO state-map JSON](<../data/BFRO-reports-states-map.json>) | Not checked | Unknown | Unknown | Acquired |
| [Legacy BFRO KML](<../data/BFRO-All-Reports.kml>) | Not checked | Unknown | Unknown | Acquired |
| [BFRO reviewed derived dataset](<../data/analysis/bfro-refresh/update-20261212/reviewed-dataset/reports.jsonl>) | Not checked | Unknown | Not applicable | Derived |
| [Bobbie Short sighting catalog](<../data/Bobbie-Short-sightings-catalog.json>) | Not checked | Unknown | Unknown | Legacy (superseded) |
| [Bobbie Short reviewed source accounts](<../data/Bobbie-Short-accounts-reviewed.json>) | Not checked | Unknown | Not applicable | Derived |
| [US state boundary records](<../data/us-state-boundaries.json>) | Not checked | Unknown | Unknown | Acquired |
| [US state polygons map](<../data/US-States-Polygons-Map.json>) | Not checked | Unknown | Unknown | Acquired |
| Mapping Sasquatch Drive reference bundle | Not checked | Unknown | 2026-09-14 | Acquired |
| [BFRO KMZ NetworkLink wrapper](<https://www.bfro.net/app/AllReports.kmz>) | Not checked | Unknown | 2026-09-14 23:45 UTC | Acquired |
| [BFRO live KMZ placemarks](<https://www.bfro.net/app/AllReportsKMZ.aspx>) | Not checked | Unknown | 2026-12-12 13:13 UTC | Acquired |
| [BFRO report HTML and parsed source snapshot](<https://www.bfro.net/GDB/default.asp>) | Not checked | Unknown | 2026-12-12 13:14 UTC | Incremental update |

### BFRO update

The [full crawl](<../data/analysis/bfro-refresh/full-20260914/collection-summary.json>) started on 2026-09-14 and collected 5,541 report IDs. The [incremental fetch](<../data/analysis/bfro-refresh/update-20261212/summary.json>) on 2026-12-12 checked 93 index pages and fetched 44 report pages. It added 30 reports, updated 2 existing records and found 12 unchanged. Older pages outside that selection were not fetched again.

The [reviewed export](<../data/analysis/bfro-refresh/update-20261212/reviewed-dataset/reports.jsonl>) was built 2026-12-12 13:19 UTC. It contains 5,571 IDs, including 5,570 current records and 1 archived. Of these, 4,429 have usable map points. See the [coverage analysis](<../data/analysis/bfro-refresh/update-20261212/reviewed-dataset/analysis/coverage.json>).

The [live KMZ](<../data/analysis/bfro-refresh/update-20261212/AllReports-live.kmz>) contains 4,511 report IDs. Compared with 4,483 in the earlier map, 28 were added, 12 changed and 0 were removed. These are map feed changes. A report can appear in the source archive without a map point.

### Other local processing

[Bobbie Short sighting catalog](<../data/Bobbie-Short-sightings-catalog.json>) failed its local completeness audit on 2026-10-08. See the [audit findings](bobbie-short-completeness-audit.md); this is not a new scrape date.

[Bobbie Short reviewed source accounts](<../data/Bobbie-Short-accounts-reviewed.json>) was built 2026-10-08 17:15 UTC; this was a local rebuild, not a new source fetch.

## Candidate report archives and streams

| Source | Upstream checked | Source update | Last successful fetch | Status |
| --- | --- | --- | --- | --- |
| [r/bigfoot (Reddit)](<https://www.reddit.com/r/bigfoot/>) | 2026-10-08 | Unknown | Not collected | Approval required |
| [r/bigfootsightings (Reddit)](<https://www.reddit.com/r/bigfootsightings/>) | 2026-10-08 | Unknown | Not collected | Approval required |
| [Alberta Sasquatch Organization original reports](<https://sasquatchalberta.com/>) | 2026-10-08 | 2020-12-14 | Not collected | Not collected |
| [Australian Yowie Research report database](<https://www.yowiehunters.com.au/>) | 2026-10-08 | Unknown | Not collected | Not collected |
| [Bigfoot Mapping Project / BigfootMap](<https://www.bigfootmap.com/>) | 2026-10-08 | Unknown | Not collected | Not collected |
| [Phantoms & Monsters](<https://phantomsandmonsters.com/>) | 2026-10-08 | Unknown | Not collected | Not collected |
| [Squatchable](<https://squatchable.com/>) | 2026-10-08 | Unknown | Not collected | Not collected |
| [John Green database, preserved export by jameskbride](<https://github.com/jameskbride/sasquatch-data-json>) | 2026-10-08 | Unknown | Not collected | Not collected |
| [Kentucky Bigfoot Research Organization report archive](<https://www.kentuckybigfoot.com/new_reports.htm>) | 2026-10-08 | Unknown | Not collected | Not collected |
| [Mangani Comprehensive Mapping Project mirror](<https://sasquatchalberta.com/downloads/bigfoot-reports-comprehensive-mapping-project/>) | 2026-10-08 | Unknown | Not collected | Not collected |
| [North American Wood Ape Conservancy encounter reports](<https://reports.woodape.org/data/>) | 2026-10-08 | Unknown | Not collected | Not collected |
| [OregonBigfoot.com sightings database](<https://oregonbigfoot.com/database.php>) | 2026-10-08 | Unknown | Not collected | Not collected |
| [Pennsylvania Bigfoot Society archives](<https://www.pabigfoot.com/archived-sightings.html>) | 2026-10-08 | Unknown | Not collected | Not collected |
| [Bigfoot and Beyond with Cliff and Bobo](<https://www.bigfootandbeyondpodcast.com/>) | 2026-10-08 | Unknown | Not collected | Not collected |
| [Bigfoot Society episode pages and blog](<https://www.bigfootsocietypodcast.com/>) | 2026-10-08 | Unknown | Not collected | Not collected |
| [My Bigfoot Sighting public podcast](<https://www.spreaker.com/podcast/my-bigfoot-sighting--5101987>) | 2026-10-08 | Unknown | Not collected | Not collected |
| [PNW Bigfoot Search reports and field updates](<https://www.pnwbigfootsearch.com/reports>) | 2026-10-08 | Unknown | Not collected | Not collected |
| [Rocky Mountain Sasquatch Organization blog](<https://rmsobigfoot.blogspot.com/>) | 2026-12-12 | Unknown | 2026-12-28 23:48 UTC | Recent feed (25 items) |
| [Sasquatch Chronicles listener reports and public episodes](<https://sasquatchchronicles.com/>) | 2026-10-08 | Unknown | Not collected | Not collected |
| [Subarctic Alaska Sasquatch reports](<https://subarcticalaskasasquatch.com/>) | 2026-12-12 | Unknown | Not collected | Not collected |
| [ThinkerThunker's Proof of Bigfoot](<https://thethinkerthunker.substack.com/archive>) | 2026-12-29 | Unknown | Not collected | Not collected |
| [YowieSightings.com state reports and news](<https://yowiesightings.com/state-reports.html>) | 2026-10-08 | Unknown | Not collected | Not collected |
| [BFRO Updates (X)](<https://x.com/BFRO_Updates>) | 2026-10-08 | Unknown | Not collected | Not collected |
| [Bigfoot Society (X)](<https://x.com/bigfoot_society>) | 2026-10-08 | Unknown | Not collected | Not collected |
| [Matt Moneymaker (X)](<https://x.com/MattMoneymaker1>) | 2026-10-08 | Unknown | Not collected | Not collected |
| [Rocky Mountain Sasquatch / RMSO (X)](<https://x.com/RMSOBigfoot>) | 2026-12-12 | Unknown | Not collected | Historical link only |
| [Sasquatch Chronicles (X)](<https://x.com/sasquatchchron>) | 2026-10-08 | Unknown | Not collected | Not collected |
| [ThinkerThunker (X)](<https://x.com/ThinkerThunker>) | 2026-12-29 | Unknown | Not collected | Not collected |
| [Thomas Marcum / The Crypto Crew (X)](<https://x.com/ThomasMarcumTCC>) | 2026-10-08 | Unknown | Not collected | Not collected |
| [Base Camp Chris (YouTube)](<https://www.youtube.com/channel/UC9d3IC4jpy9NmdISrwjIX0g>) | 2026-12-12 | Unknown | 2026-12-29 00:47 UTC | Recent feed (15 items) |
| [Bigfoot Society (YouTube)](<https://www.youtube.com/@BigfootSociety>) | 2026-10-08 | Unknown | Not collected | Not collected |
| [Cabin in the Woods (YouTube)](<https://www.youtube.com/channel/UCEHibL-s83HaKEwrCvljTrw>) | 2026-12-12 | Unknown | 2026-12-29 00:47 UTC | Recent feed (15 items) |
| [My Bigfoot Sighting (YouTube)](<https://www.youtube.com/@MyBigfootSighting>) | 2026-10-08 | Unknown | Not collected | Not collected |
| [Rocky Mountain Sasquatch (YouTube)](<https://www.youtube.com/channel/UCb2B7zBcor24wwAIhEFAUpQ>) | 2026-12-12 | Unknown | 2026-12-29 00:47 UTC | Recent feed (15 items) |
| [Sasquatch Chronicles official channel (YouTube)](<https://www.youtube.com/channel/UCKaj8rccZ9n6d0dPgHsZmBg>) | 2026-10-08 | Unknown | Not collected | Not collected |
| [SASQUATCH THEORY (YouTube)](<https://www.youtube.com/@SASQUATCHTHEORY>) | 2026-10-08 | Unknown | Not collected | Not collected |
| [Subarctic Alaska Sasquatch (YouTube)](<https://www.youtube.com/channel/UCcCU9zeM05A1pLz3DxQPIWw>) | 2026-12-12 | Unknown | 2026-12-29 00:47 UTC | Recent feed (15 items) |
| [The Whoop Project (YouTube)](<https://www.youtube.com/channel/UC_2IwGWNLONpSnRWOrQXteg>) | 2026-12-29 | Unknown | 2026-12-29 00:47 UTC | Recent feed (15 items) |
| [ThinkerThunker (YouTube)](<https://www.youtube.com/channel/UCO1tABYyf7OHwv5hNIyckzQ>) | 2026-12-29 | Unknown | 2026-12-29 00:47 UTC | Recent feed (15 items) |
| [Yowiehunters Witness Reports (YouTube)](<https://www.youtube.com/channel/UCJc4xuqi8BHCOm_PxIhP66Q>) | 2026-10-08 | Unknown | Not collected | Not collected |

### Recent feed windows

These counts describe publication metadata and links. One report can appear in several places. The newest item observed dates a publication and does not establish an encounter date or complete archive coverage.

| Feed | Newest publication observed |
| --- | --- |
| [Rocky Mountain Sasquatch Organization blog](<https://rmsobigfoot.blogspot.com/feeds/posts/default>) | 2026-12-28 14:32 UTC |
| [Base Camp Chris](<https://www.youtube.com/feeds/videos.xml?channel_id=UC9d3IC4jpy9NmdISrwjIX0g>) | 2026-12-27 15:00 UTC |
| [Cabin in the Woods](<https://www.youtube.com/feeds/videos.xml?channel_id=UCEHibL-s83HaKEwrCvljTrw>) | 2026-12-28 15:01 UTC |
| [Rocky Mountain Sasquatch](<https://www.youtube.com/feeds/videos.xml?channel_id=UCb2B7zBcor24wwAIhEFAUpQ>) | 2026-12-27 15:00 UTC |
| [Subarctic Alaska Sasquatch](<https://www.youtube.com/feeds/videos.xml?channel_id=UCcCU9zeM05A1pLz3DxQPIWw>) | 2026-12-04 19:16 UTC |
| [The Whoop Project](<https://www.youtube.com/feeds/videos.xml?channel_id=UC_2IwGWNLONpSnRWOrQXteg>) | 2026-12-19 05:08 UTC |
| [ThinkerThunker](<https://www.youtube.com/feeds/videos.xml?channel_id=UCO1tABYyf7OHwv5hNIyckzQ>) | 2026-12-11 21:38 UTC |

## Deferred sources

| Source | Upstream checked | Source update | Last successful fetch | Status |
| --- | --- | --- | --- | --- |
| [Gulf Coast Bigfoot Research Organization](<https://www.gcbro.com/>) | 2026-10-08 | Unknown | Not collected | Deferred |
| [Sasquatch Data Project](<https://www.sasquatchdataproject.com/the-dataset>) | 2026-10-08 | Unknown | Not collected | Deferred |
| [Sasquatch Information Society search](<https://bigfootinfo.org/search-sightings/>) | 2026-10-08 | Unknown | Not collected | Deferred |

## Individual Drive files

These are reference files, media and project assets. A file count is not a sighting count. Source modification is Drive metadata; copied-on is the local acquisition date. All listed local hashes match the acquisition inventory.

| Local file | Copied on | Source modified | Bytes |
| --- | --- | --- | ---: |
| [bfrecordings-vol1-booklet.pdf](<../data/references/bfrecordings-vol1-booklet.pdf>) | 2026-09-14 | 2026-07-24 20:20 UTC | 22,647,031 |
| [bfrecordings-vol2-booklet.pdf](<../data/references/bfrecordings-vol2-booklet.pdf>) | 2026-09-14 | 2025-06-02 23:28 UTC | 5,100,941 |
| [BigfootRecordings_Vol1.zip](<../data/references/BigfootRecordings_Vol1.zip>) | 2026-09-14 | 2025-06-02 23:18 UTC | 57,777,849 |
| [BigfootRecordings_Vol1/01 Complete Story With Bigfoot Sounds.mp3](<../data/references/BigfootRecordings_Vol1/01 Complete Story With Bigfoot Sounds.mp3>) | 2026-09-14 | 2012-05-26 18:31 UTC | 54,209,275 |
| [BigfootRecordings_Vol1/02 Attention Display Only.mp3](<../data/references/BigfootRecordings_Vol1/02 Attention Display Only.mp3>) | 2026-09-14 | 2012-05-26 18:31 UTC | 955,829 |
| [BigfootRecordings_Vol1/02 Attention Display Only.wav](<../data/references/BigfootRecordings_Vol1/02 Attention Display Only.wav>) | 2026-09-14 | 2025-06-02 23:35 UTC | 3,504,766 |
| [BigfootRecordings_Vol1/03 Aggressive Display Only.mp3](<../data/references/BigfootRecordings_Vol1/03 Aggressive Display Only.mp3>) | 2026-09-14 | 2012-05-26 18:31 UTC | 526,377 |
| [BigfootRecordings_Vol1/04 Male And Female Bigfoot Interacting.mp3](<../data/references/BigfootRecordings_Vol1/04 Male And Female Bigfoot Interacting.mp3>) | 2026-09-14 | 2012-05-26 18:31 UTC | 806,004 |
| [BigfootRecordings_Vol1/05 Whistle Sequence, Interacting With Men.mp3](<../data/references/BigfootRecordings_Vol1/05 Whistle Sequence, Interacting With Men.mp3>) | 2026-09-14 | 2012-05-26 18:31 UTC | 995,969 |
| [BigfootRecordings_Vol2.zip](<../data/references/BigfootRecordings_Vol2.zip>) | 2026-09-14 | 2025-06-02 23:18 UTC | 58,133,251 |
| [BigfootRecordings_Vol2/01 Bigfoot Interaction I.mp3](<../data/references/BigfootRecordings_Vol2/01 Bigfoot Interaction I.mp3>) | 2026-09-14 | 2012-05-26 18:42 UTC | 19,521,970 |
| [BigfootRecordings_Vol2/02 Bigfoot Interaction II.mp3](<../data/references/BigfootRecordings_Vol2/02 Bigfoot Interaction II.mp3>) | 2026-09-14 | 2012-05-26 18:42 UTC | 6,758,752 |
| [BigfootRecordings_Vol2/03 Bigfoot Interaction III.mp3](<../data/references/BigfootRecordings_Vol2/03 Bigfoot Interaction III.mp3>) | 2026-09-14 | 2012-05-26 18:43 UTC | 13,631,256 |
| [BigfootRecordings_Vol2/04 Epilogue.mp3](<../data/references/BigfootRecordings_Vol2/04 Epilogue.mp3>) | 2026-09-14 | 2012-05-26 18:43 UTC | 6,678,490 |
| [BigfootRecordings_Vol2/05 Rapid-Fire Sequence.mp3](<../data/references/BigfootRecordings_Vol2/05 Rapid-Fire Sequence.mp3>) | 2026-09-14 | 2012-05-26 18:43 UTC | 1,983,983 |
| [BigfootRecordings_Vol2/06 Rhythmic Sequence.mp3](<../data/references/BigfootRecordings_Vol2/06 Rhythmic Sequence.mp3>) | 2026-09-14 | 2012-05-26 18:43 UTC | 768,974 |
| [BigfootRecordings_Vol2/07 Whistle Interaction.mp3](<../data/references/BigfootRecordings_Vol2/07 Whistle Interaction.mp3>) | 2026-09-14 | 2012-05-26 18:43 UTC | 1,026,020 |
| [BigfootRecordings_Vol2/08 Anguish Sequence.mp3](<../data/references/BigfootRecordings_Vol2/08 Anguish Sequence.mp3>) | 2026-09-14 | 2012-05-26 18:43 UTC | 1,888,058 |
| [BigfootRecordings_Vol2/09 Vocal Interaction.mp3](<../data/references/BigfootRecordings_Vol2/09 Vocal Interaction.mp3>) | 2026-09-14 | 2012-05-26 18:43 UTC | 6,064,725 |
| [BigfootRecordings_Vol2/10 911 Call.mp3](<../data/references/BigfootRecordings_Vol2/10 911 Call.mp3>) | 2026-09-14 | 2012-05-26 18:43 UTC | 2,587,715 |
| [Mapping Sasquatch Features Roadmap.txt](<../data/references/Mapping Sasquatch Features Roadmap.txt>) | 2026-09-14 | 2026-06-10 15:42 UTC | 5,854 |
| [mapping Sasquatch Reddit post.txt](<../data/references/mapping Sasquatch Reddit post.txt>) | 2026-09-14 | 2026-06-10 15:43 UTC | 3 |
| [Mapping Sasquatch.txt](<../data/references/Mapping Sasquatch.txt>) | 2026-09-14 | 2026-03-13 13:06 UTC | 12,395 |
| [Pictures/bf-silohuette.svg](<../data/references/Pictures/bf-silohuette.svg>) | 2026-09-14 | 2026-03-21 18:56 UTC | 5,829 |
| [Pictures/bigfoot.png](<../data/references/Pictures/bigfoot.png>) | 2026-09-14 | 2026-02-08 15:15 UTC | 2,452,101 |
| [Pictures/favicon.png](<../data/references/Pictures/favicon.png>) | 2026-09-14 | 2026-02-08 15:15 UTC | 453,386 |
| [Pictures/pg-frame.jpg](<../data/references/Pictures/pg-frame.jpg>) | 2026-09-14 | 2026-07-07 22:42 UTC | 46,945 |
| [Pictures/sasquatch-1.png](<../data/references/Pictures/sasquatch-1.png>) | 2026-09-14 | 2026-07-07 22:53 UTC | 2,202,155 |
| [Pictures/sasquatch-10.png](<../data/references/Pictures/sasquatch-10.png>) | 2026-09-14 | 2026-07-07 22:59 UTC | 2,254,590 |
| [Pictures/sasquatch-11.png](<../data/references/Pictures/sasquatch-11.png>) | 2026-09-14 | 2026-07-07 22:59 UTC | 1,884,783 |
| [Pictures/sasquatch-2.png](<../data/references/Pictures/sasquatch-2.png>) | 2026-09-14 | 2026-07-07 22:59 UTC | 2,333,586 |
| [Pictures/sasquatch-3.png](<../data/references/Pictures/sasquatch-3.png>) | 2026-09-14 | 2026-07-07 22:59 UTC | 1,889,810 |
| [Pictures/sasquatch-4.png](<../data/references/Pictures/sasquatch-4.png>) | 2026-09-14 | 2026-07-07 22:59 UTC | 2,258,125 |
| [Pictures/sasquatch-5.png](<../data/references/Pictures/sasquatch-5.png>) | 2026-09-14 | 2026-07-07 22:59 UTC | 2,194,898 |
| [Pictures/sasquatch-6.png](<../data/references/Pictures/sasquatch-6.png>) | 2026-09-14 | 2026-07-07 22:59 UTC | 2,031,655 |
| [Pictures/sasquatch-7.png](<../data/references/Pictures/sasquatch-7.png>) | 2026-09-14 | 2026-07-07 22:59 UTC | 2,352,342 |
| [Pictures/sasquatch-8.png](<../data/references/Pictures/sasquatch-8.png>) | 2026-09-14 | 2026-07-07 22:59 UTC | 2,354,702 |
| [Pictures/sasquatch-9.png](<../data/references/Pictures/sasquatch-9.png>) | 2026-09-14 | 2026-07-07 22:59 UTC | 2,252,281 |
| [Pictures/x-header.png](<../data/references/Pictures/x-header.png>) | 2026-09-14 | 2026-02-08 15:15 UTC | 2,452,101 |
| [Rapid_Fire_Analysis_Report.pdf](<../data/references/Rapid_Fire_Analysis_Report.pdf>) | 2026-09-14 | 2025-06-02 23:46 UTC | 2,097 |
| [Sasquatch_Speech_Analysis_Report.pdf](<../data/references/Sasquatch_Speech_Analysis_Report.pdf>) | 2026-09-14 | 2025-06-02 23:48 UTC | 3,126 |
| [sierra_samurai.mp3](<../data/references/sierra_samurai.mp3>) | 2026-09-14 | 2025-06-02 23:13 UTC | 173,108 |
| [sierra_samurai2.mp3](<../data/references/sierra_samurai2.mp3>) | 2026-09-14 | 2025-06-02 23:14 UTC | 368,248 |
| [The-de-facto-Sasquatch-Behaviors-PART-1.pdf](<../data/references/The-de-facto-Sasquatch-Behaviors-PART-1.pdf>) | 2026-09-14 | 2025-06-08 12:13 UTC | 5,868,461 |
| [The-de-facto-Sasquatch-Behaviors-PART-2.pdf](<../data/references/The-de-facto-Sasquatch-Behaviors-PART-2.pdf>) | 2026-09-14 | 2026-07-24 20:16 UTC | 3,931,281 |

The JSON register retains a file hash and a stable, hashed source ID for each entry. Original Drive links and identifiers remain in the local inventory. Copying a file does not establish media ownership or completeness.
