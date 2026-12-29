# Mapping Sasquatch design studies

Open [the comparison](index.html) in a browser. Each preview menu changes both images. Select a screenshot to zoom in, or try the working [Atlas](screen.html#atlas), [Patterns](screen.html#patterns) or [Field notes](screen.html#journal) prototype. The original proposal uses the PNGs one directory up.

The first three mockups run offline without a build or API key. External report links need an internet connection. Bookmarks stay in the current browser when local storage is available. The prototypes are separate from the production app.

## National atlas

With the local BFRO details restored, run `python -B docs/redesign/concepts/national/data.py` to create the local preview extract. It is excluded from Git.

Start the fourth mockup from the repository root with `node docs/redesign/concepts/national/serve.mjs`. Open [the live national atlas](http://127.0.0.1:5188/concepts/national/) or [the four-way comparison](http://127.0.0.1:5188/concepts/). The local preview serves only this redesign tree and loads the existing `VITE_GOOGLE_MAPS_API_KEY` from the app's environment. Real map loads can incur Google Maps usage charges. The [local outline](http://127.0.0.1:5188/concepts/national/?map=outline) skips the Google request. It also serves as the automatic fallback when Google is unavailable. Its Natural Earth outlines are generalized, especially at high zoom. The national screenshots on the comparison page use this local outline.

- **Overview** centers the contiguous US. Use the fit control to include the full extent of the current results. The initial archive contains 5,541 reviewed reports from September 14, 2026. Of these, 4,403 have map points. The 1,138 remaining reports are searchable and available through the list-only filter.
- **Olympic Peninsula** restricts the index and list to the original four counties. **Ozette Lake** shows two BFRO reports at different locations. Select the highlighted 2 to see them separate. **Shared location** expands three reports at a single approximate point in Thurston County. Select an ID to read the excerpt. The fan draws labels around the stored anchor without moving any source location.
- Numbered circles represent reports, including repeat accounts. Selecting a group highlights its child markers, retains nearby groups for context and scopes the results to the selected group. The back control restores the previous map view. Identical positions and points that still overlap at zoom 18 have a list and a fan. The 38 identical positions represent 81 reports.
- Report excerpts are abbreviated or omitted. Some headlines have introductory wording removed. This is a local design study. Review data rights and personal information before public use.

Run `node --test docs/redesign/concepts/national/indexer.test.mjs` to check report membership at all zoom levels and time the local index. With the server running, `node docs/redesign/concepts/national/check.cjs` checks six viewport sizes and regenerates the national preview PNGs. Append `google` for a live desktop and mobile UI check. This uses Chrome and Playwright. Frame intervals in this check are sampled during a split in headless Chrome and vary by device. They do not measure network or tile completion times.

`national/data.py` rebuilds the BFRO extract. `national/borders.py` fetches [Natural Earth public domain geography](https://www.naturalearthdata.com/about/terms-of-use/) to rebuild the optional outline. The live [Google Maps JavaScript API](https://developers.google.com/maps/documentation/javascript/reference/map) uses a flat north-up camera and a separate, viewport-limited button layer. [Supercluster](https://github.com/mapbox/supercluster) and KDBush are included with their licenses in `national/vendor/`.

## Review paths

- In Atlas, search for `47855`. This report has no usable coordinates. Open it and close it to return to the results.
- In Patterns, compare July with winter. July has 14 reports, including one without a map point. Winter has 10. The chart uses the encounter date or the recorded season. Counts measure reports and can include retellings.
- In Field notes, turn to Shi Shi Beach and choose **View map**. Check the source via **Read account**.

## Scope and sources

The September 14, 2026 reviewed BFRO snapshot supplies 101 reports from Clallam, Jefferson, Grays Harbor and Mason counties in Washington. Of those, 92 have approximate points. The prototype uses a fixed terrain image with overlaid interactive markers. Its bounds, date range and text assume this snapshot. Density depends on the displayed scale.

The three featured stories use editorial headlines, summaries and attributed excerpts. The four PNG illustrations are AI-generated and are kept separately from the data. No illustration represents photographic evidence.

The map uses [Mapzen terrain](https://registry.opendata.aws/terrain-tiles/) and generalized water and road data from [OpenFreeMap](https://openfreemap.org/), [OpenMapTiles](https://openmaptiles.org/) and [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). See **Sources** in the prototype for full credits. Font licenses are in `fonts/`.

## Rebuild

Run these commands in this directory if you want to rebuild the regional basemaps and report sample. Python requires NumPy and Pillow. The first two commands access the network on a cache miss and store tiles under the repository’s `tmp/` directory. The fixed vector tile release may eventually become unavailable. Keep the included masks and illustrations.

```sh
python sources.py
python linework.py --fetch
python prepare.py
```

To regenerate only the preview images and check the interactions, run `node render.cjs check` with Playwright and Chrome available. Set `CHROME` for a custom browser executable. The script exports the desktop and phone PNGs to `previews/` and writes additional test sizes to `tmp/olympic-screens/` at the repository root.
