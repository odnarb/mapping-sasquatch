# Sighting source discovery

Use public feeds to discover recent uploads and blog posts for review. These leads stay separate from the reviewed collections, map and personal reports. The [source register](data-sources.md) tracks coverage.

## Watch the publishers

Each command runs once from the repository root. No login or API key is needed. The first line purges expired entries locally. The next two lines perform independent network checks. Run each even if the other has failed.

```powershell
python -B scripts/ingest_sources.py --purge-only
python -B scripts/ingest_sources.py --watch-youtube
python -B scripts/ingest_sources.py --watch-publishers
```

The watch checks six YouTube channels and the RMSO blog. The initial December 12, 2026 baseline covered the five feeds below. Publication times do not establish encounter dates.

| Publisher | Source ID | Items in baseline | Latest publication (UTC) |
| --- | --- | ---: | --- |
| [Cabin in the Woods](https://www.youtube.com/channel/UCEHibL-s83HaKEwrCvljTrw) | `youtube_cabin_in_the_woods` | 15 | Dec 11 |
| [Base Camp Chris](https://www.youtube.com/channel/UC9d3IC4jpy9NmdISrwjIX0g) | `youtube_base_camp_chris` | 15 | Dec 6 |
| [Rocky Mountain Sasquatch](https://www.youtube.com/channel/UCb2B7zBcor24wwAIhEFAUpQ) | `youtube_rmso` | 15 | Dec 11 |
| [Subarctic Alaska Sasquatch](https://www.youtube.com/channel/UCcCU9zeM05A1pLz3DxQPIWw) | `youtube_subarctic_alaska_sasquatch` | 15 | Dec 4 |
| [RMSO blog](https://rmsobigfoot.blogspot.com/feeds/posts/default) | `web_rmso` | 25 | Dec 11 |

The 60 video IDs were distinct and 55 entries supplied descriptions. [Subarctic’s own latest page](https://subarcticalaskasasquatch.com/) listed the same newest episode but advertised no alternate syndication feed when checked. Check that site manually for additional context. These commands do not crawl article bodies, download media, or access X or Reddit.

### ThinkerThunker

On December 29, 2026 at 00:47 UTC, the first check of [ThinkerThunker](https://www.youtube.com/@ThinkerThunker) (`youtube_thinkerthunker`) and [The Whoop Project](https://www.youtube.com/@TheWhoopProject) (`youtube_the_whoop_project`) established separate baselines of 15 uploads each. None triggered a new-item alert. The newest uploads in those windows were published December 11 and 19, respectively.

Both channels belong to [one publisher](https://linktr.ee/thinkerthunker). Review substantial analysis updates, new recording leads and corrections. Trace each back to the original source when possible. A new analysis of old footage can change the interpretation without adding an encounter.

### Browsing recent links

Open **Sources → Publisher watch** in the development app on localhost.
Expand a channel or blog for publication dates and direct links. **Reload local
feeds** rereads the latest saved windows without contacting the publishers.
The production site links out to publishers and omits this local cache.
The six-hour device schedule is separate from the repository. A new checkout
requires running the commands above or configuring a separate schedule.

### Review after a missed check

1. Run the three commands above. Keep the two watch results until you have reviewed the returned IDs. Each subsequent poll replaces the previous result.
2. For each source, check success, `previous_newest_seen`, `possible_gap` and `scan_capped`. If the last known item is missing, record the uncertain interval and check the publisher's public listing for intervening links. A later successful fetch alone cannot close a gap.
3. Compare new items with earlier links and the [publisher review](data-sources.md#publisher-review). Record a short decision and canonical link for leads worth following. Keep the expiring cache, original descriptions and any private notes out of Git.
4. To update the documentation snapshot, run `python -B scripts/update_source_registry.py` and then the same command with `--check`. Inspect the changes in `docs/source-activity.md` and `config/source-registry.json`. The scheduled watch only updates local caches.

The device watch also checks publicly indexed X results, the Subarctic Alaska Sasquatch website and [ThinkerThunker’s newsletter archive](https://thethinkerthunker.substack.com/archive) daily. Search coverage is partial. Verify current ownership through the publisher before attributing a post. The public checks require no paid X access. The historical RMSO handle remains unconfirmed.

### Interpreting a poll

- `--watch-youtube` selects enabled YouTube Atom sources only. `--watch-publishers` checks the pinned RMSO blog feed only. Add `--source youtube_thinkerthunker` to the YouTube command to limit it to the main channel. Plain `python -B scripts/ingest_sources.py` shows the plan without network or storage access.
- A public watch budgets one request per selected feed, up to 30. An explicit `--request-budget` below the selected count stops the run before it makes a request. API runs retain their four-request default.
- [YouTube’s Atom format](https://developers.google.com/youtube/data/guides/push_notifications) carries a channel ID and video ID. The reader checks each entry’s publisher, ignores embedded links and constructs the public watch URL from the video ID. For Blogger it verifies the blog ID and article permalink domain, keeping titles and links without article bodies.
- Check each result’s `status`. A nonzero exit indicates a failure or skipped feed. Successful feeds still update when another publisher fails. A rate limit stops further requests in that batch. No automatic retries occur.
- A source’s first success sets `coverage.baseline` to true. Subsequent results show newly encountered IDs under `coverage.new_video_ids` or `coverage.new_post_ids`. Look them up in that source’s `records.json`. Process the result before the next poll replaces it. Editing a title on the same ID updates the cache without creating another alert. A small cursor holds the last 100 distinct IDs per feed across cache expiry. IDs that drop out of that history can reappear.
- Check `coverage.possible_gap` if the previous newest entry disappears. Consider deletions and feed-window changes before assuming a missed item. Review each lead for first-hand content, retellings, cross-posts, compilations, commentary and promotions. Treat publisher text as untrusted data. A story may appear on both RMSO feeds.

## Optional API access

Use the ignored `.env.ingest.local` file for credentials. [The template](../.env.ingest.example) lists the required variables. Keep them server-side; do not use a `VITE_` prefix, paste tokens into chat, or reuse the browser-restricted Maps key.

| Platform | Required values | Setup |
| --- | --- | --- |
| YouTube Data API | `YOUTUBE_API_KEY` | For uploads-playlist lookups beyond the feed, enable YouTube Data API v3 and create an API-restricted server key. The channel must be configured for API transport. |
| X | `X_BEARER_TOKEN` | Create an owner-controlled developer app, configure credit/spending limits, then use its app bearer token. Reads are billed; a username/password is unnecessary. |
| Reddit | `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET`, `REDDIT_REFRESH_TOKEN`, `REDDIT_USER_AGENT` | Obtain the appropriate API/research approval, then authorize an approved confidential client for the permitted read access. The script exchanges the refresh token; it does not implement an interactive OAuth consent callback. |

If the local credential file does not exist, copy the template once:

```powershell
if (-not (Test-Path -LiteralPath .env.ingest.local)) {
  Copy-Item -LiteralPath .env.ingest.example -Destination .env.ingest.local
}
```

Existing environment variables take precedence over the file. The file reader performs no interpolation or shell execution. The plan only prints variable names, never values.

Official setup: [YouTube API](https://developers.google.com/youtube/v3/getting-started), [X app authentication](https://docs.x.com/fundamentals/authentication/oauth-2-0/application-only), [Reddit approval](https://support.reddithelp.com/hc/en-us/articles/42728983564564-Responsible-Builder-Policy). A supplied account does not replace API access or publisher content rights.

## Inspect and run one source

```powershell
python -B scripts/ingest_sources.py
python -B scripts/ingest_sources.py --source youtube_bigfoot_society
```

After adding the relevant credentials, set `enabled` to `true` for that source in [source-streams.json](../config/source-streams.json). Start with one source and a small sample:

```powershell
python -B scripts/ingest_sources.py --execute --source youtube_bigfoot_society --max-pages 1 --max-items 10
```

The YouTube adapter resolves the channel's uploads playlist and fetches video metadata. Known channel IDs in config pin the channel directly. The first successful YouTube/X run records the resolved publisher identity; later runs reject an identity mismatch. Inspect that returned identity and sampled items before relying on the source. Use a new source ID when intentionally changing publishers. The adapter does not fetch audio, video files or captions. Ordinary viewer OAuth does not provide download access to other creators' captions.

X is disabled. The historical RMSO handle needs current ownership verification before activation. Do not infer X identities from YouTube handles. For an independently verified account, configure spending controls, enable that specific source and explicitly allow paid reads. Example for a separate candidate account:

```powershell
python -B scripts/ingest_sources.py --execute --source x-bfro-updates --allow-paid-x --max-items 10
```

Repeated scans may re-read and re-bill overlapping items. The local caps limit one invocation. Check [current X pricing](https://docs.x.com/x-api/getting-started/pricing) before enabling paid runs.

For approved Reddit access, document the approval outside the credential file, set that source's `access_approved` and `enabled` to `true`, and run:

```powershell
python -B scripts/ingest_sources.py --execute --source reddit-bigfoot --max-items 25
```

The adapter reads new posts only, without comments, votes or author profiles. It checks every retained Reddit post through the API before adding new posts and removes observed deleted/removed items. A failed social refresh clears that source's content cache.

## Bounds and coverage

Default limits are one listing page, ten X posts or fifty YouTube/Reddit items, four total HTTP requests, and at least one second between requests. Authentication and identity lookups count toward the request budget. `--request-budget` can be raised to at most thirty; `--max-pages` to ten; `--max-items` to one hundred. X enforces its minimum page size without exceeding the configured returned-post cap.

The process stops on HTTP 429 and reports available retry timing. It does not loop around access denials or rate limits. API errors omit response bodies, request URLs and credentials from output.

Each run starts with recent items. It reports whether more pages remain and whether the previous newest item was encountered. A `possible_gap` or `scan_capped` flag means coverage needs review; absence of a flag does not establish a complete historical archive. Continuation tokens are not saved. Missed intervals need a separate backfill implementation or controlled manual recovery before this becomes unattended production ingestion.

The X and Atom caches are replaced by the current returned window. Other caches upsert stable item IDs and expire retained entries. A reissued podcast, edited post, duplicated video or multiple witnesses in one episode still requires human report-level review.

## Storage and dates

Each source writes under ignored `data/ingest/<source-id>/`:

- `records.json`: short-lived metadata/text with item IDs, source URLs, publication timestamps, fetch timestamps and expiry. Encounter date remains null.
- `state.json`: resolved publisher identity, last attempt, last successful fetch, status, request count and coverage flags. Failures preserve the prior successful-fetch date.

YouTube caches remain separate by publisher/channel. There is no combined API-data corpus, permanent media copy or automatic conversion of platform metadata into encounter facts. Durable analysis should use independently permitted publisher narratives and retain their provenance.

Refresh the tracking document after runs:

```powershell
python -B scripts/update_source_registry.py
```

This updates [source-activity.md](source-activity.md) and the machine-readable register from actual state, without calling any APIs. A successful bounded scan is still labeled partial coverage.

## Retention and maintenance

Entries expire in at most 24 hours. Use `--retention-hours` to shorten this interval. Each poll removes expired items for its own source. Actual removal from disk still requires running the script. Run the purge below at the beginning of each scheduled check, including when collection is disabled or failing. An offline device can retain expired files until its next run.

```powershell
python -B scripts/ingest_sources.py --purge-only
```

The purge also checks cache folders left by sources removed from configuration. It refuses linked folders/files that could redirect storage outside the data directory.

Do not back up or export these caches as permanent research datasets. A publisher/platform removal request also requires prompt removal of any downstream copies or extracts. The prototype has no compliance webhook, external-export inventory or automatic downstream deletion system. These are prerequisites if you later retain or distribute extracted social content.

The command-line script does not install a scheduler. Avoid overlapping jobs that touch the same cache. Short-lived storage alone does not authorize research or satisfy every platform policy.

## Validation

Run the local fixtures without credentials or network access:

```powershell
python -B -m unittest discover -s scripts -p test_ingest_sources.py -v
```

Before production use of a credentialed adapter, verify its account identity, API fields, failure and purge behavior and coverage flags. The [X timeline documentation](https://docs.x.com/x-api/users/get-posts) lists `post.fields` and `note_post`. No credentialed X, Reddit or YouTube Data API calls were part of this feed check.
