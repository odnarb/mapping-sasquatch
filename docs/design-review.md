<!-- Hallmark · pre-emit critique: P5 H5 E4 S5 R5 V4 -->

# Mapping Sasquatch: interface review and proposed fixes

**Reviewed:** September 14, 2026<br>
**Scope:** Existing React interface, navigation, encounter map, report details, About, submission availability, support, and 404.<br>
**Deliverable:** Design recommendations only; application files are unchanged.

## Recommendation

Keep the map as the main interface. Make the next action obvious, keep report information readable, and make navigation work on phones before investing in visual polish.

The strongest direction is a restrained field-research interface: a large map, a compact state selector, a browsable report list, and a stable detail panel. The existing forest imagery and green marker palette provide enough character. A marketing hero, decorative dashboard cards, or an elaborate new brand would distract from exploring encounters.

### Fix these first

1. **Make mobile navigation an overlay.** The current drawer compresses the page and remains open after navigation.
2. **Explain the map and disclose coverage.** State selection is not explained, and only the first 100 reports per state are shown.
3. **Replace the dense marker bubble with readable report details.** Keep the map position while someone reads.
4. **Set accurate expectations.** Submission and analysis capabilities should be clearly marked as available or planned.
5. **Connect the existing visual tokens to MUI.** Establish one type, color, spacing, and interaction system.

## Evidence and limits

Reviewed source files and the running local app at `http://127.0.0.1:5174`. Visually inspected the desktop map and a Colorado report at 1280 × 720; map, navigation, and About at 375 × 812; About at 320 × 812; submission availability at 414 × 812; and support at 768 × 900. These are sampled states, not a full responsive certification.

Confirmed live: compressed mobile navigation, the drawer staying open after routing, small centered report metadata, duplicate report titles, and horizontal scrolling on the narrow About page. The map initially displayed state outlines before basemap labels arrived; this is a loading observation, not evidence that labels are permanently absent.

Confirmed from code: the 100-report cap, missing map error UI, unused state-selector data, missing active-route treatment, and mismatched selected-marker selectors. Popup clipping near every map edge, full keyboard navigation, screen-reader behavior, color contrast, slow-network recovery, and dark mode still need dedicated verification. No claim of complete accessibility compliance is made.

### Pre-flight findings

| Area | Existing implementation | Design implication |
| --- | --- | --- |
| Framework | React 19, MUI 7, Vite; `package.json:13–28` | Improve existing components and routes in place. |
| Typography | Rufina and Raleway imported and tokenized in `src/index.css:2,47–48`; rendered About heading reports `Roboto, Helvetica, Arial, sans-serif` | Declared typography is not connected to the MUI presentation. |
| Palette | Green and gold marker tokens in `src/index.css:35–48`; default blue MUI header, purple global links, dark report popup | Consolidate these into semantic theme roles. |
| Spacing | MUI spacing through `sx` and `theme.spacing`; separate CSS values in marker styles | Keep MUI's spacing scale; map custom components to it. |
| Motion | MUI animates drawer-related margins and widths; marker stylesheet scales icons | Limit movement and respect reduced-motion preferences. |
| System | No root `design.md` or Hallmark history found | No locked theme or previous structure to enforce. |

## Prioritized usability findings

These priorities measure user impact. Hallmark's stylistic severities are listed separately below; they do not establish that the app was AI-generated.

### P0 — Mobile navigation makes the destination difficult to use

**Where:** `src/pages/components/HiddenMenu.jsx:34–61,105–139`.<br>
**Evidence:** At 375 px, opening the 240 px persistent drawer left roughly 135 px for the page. Selecting About kept the drawer open, cropped the title, and produced horizontal overflow. The close icon also appeared as an unnamed button in the accessibility tree.

**Fix:** Below the existing small-screen breakpoint, use a temporary overlay drawer, close it when a destination is selected, and restore focus to the opener when dismissed. Keep persistent navigation only where sufficient map width remains. Add an accessible close label, expanded state on the opener, and current-page indication.

**Acceptance:** At 320, 375, 414, and 768 px, opening navigation does not shrink page content; selecting a route closes it; Escape and keyboard focus work; the current route is identifiable. Fix the overflowing layout before adding any root overflow clipping.

### P1 — The map does not explain how to begin

**Where:** `src/pages/GoogleMaps.jsx:27–35,54–91`; `src/pages/components/StatePolygonsLayer.jsx:31–76`.<br>
**Evidence:** Reports are empty until a state is selected. No visible state selector, introductory instruction, active-state label, or report count explains this. `allStates` is calculated but never displayed. The mobile default zoom exposes only part of the country.

**Fix:** Add a compact, labeled state selector above the map and a brief instruction before selection. Keep clicking polygons as a second input method. Show the active state and report count, and fit the selected state's bounds. Provide a report list so selection does not depend entirely on interpreting map shapes.

**Acceptance:** A new visitor can choose a named state by keyboard or touch, see which state is active, and open a report without manually locating a marker. Alaska, Hawaii, small states, and states with no mapped reports have explicit behavior.

### P1 — Coverage is silently limited

**Where:** `src/pages/GoogleMaps.jsx:33–46`.<br>
**Evidence:** `reports.slice(0, 100)` limits each state to its first 100 records without explanation, pagination, or a visible total. This can make the map appear to represent all reports when it represents a subset.

**Fix:** Replace the 100-record cap with zoom-dependent clustering over all valid coordinates in the selected state, paired with a list that can reach every applicable record. Cluster badges show how many reports they represent; selecting one zooms into its area. At maximum useful zoom, open a list for overlapping reports. Disclose available, mappable, and filtered counts separately. See the detailed proposal below.

**Acceptance:** For a state with more than 100 records, visitors see the actual total and can access records beyond the initial subset. Counts derive from the dataset and current selection; no illustrative numbers ship as facts.

### P1 — Report details are hard to scan and constrain the map

**Where:** `src/pages/components/SightingDetails.jsx:28–40`; `src/pages/GoogleMaps.jsx:41–46`; `src/assets/sighting-marker.css:1–36`; `src/App.css:6–12`.<br>
**Evidence:** The inspected report repeats its title, displays a raw timestamp, puts coordinates before useful context, and renders a raw URL in small centered text. The bubble is anchored above the marker with a 260 px minimum width and no visible viewport-containment logic. Edge clipping is a source-based risk rather than an exhaustively tested failure.

**Fix:** Use a stable side panel on desktop and a bottom sheet on phones. Present one title, available location information, a human-readable date, class, source, then coordinates as secondary metadata. Link to the source using a short descriptive label. Define the class terminology using source-backed descriptions; do not infer credibility scores or invent missing place names.

**Acceptance:** The longest existing title and source URL fit at 320 px. Reading a report does not require keeping a marker centered. The panel has a named close control and appropriate focus behavior; returning to the map preserves selection and view. Unknown dates remain explicitly unknown.

### P1 — Capability labels promise more than the interface provides

**Where:** `src/pages/components/HiddenMenu.jsx:25–29`; `src/pages/Report.jsx:15–56`; `src/pages/About.jsx:69–72,141–153`.<br>
**Evidence:** “Submit Report” leads to an unavailable-feature explanation. About presents “Mapping + Filters” and “AI-assisted analysis” as chips, while the reviewed map offers state selection and no analysis UI. The submission page suggests exploring the map but provides no direct link for that action.

**Fix:** Mark submission availability in navigation or use a status-oriented label. Give the unavailable page a direct return-to-map action. On About, separate current capabilities from planned work; retain existing mission content while making implementation status explicit.

**Acceptance:** Visitors learn that submissions are unavailable before expecting a form. Every capability presented as current is reachable in the interface. The unavailable page has a useful next action.

### P1 — Loading, failure, and empty states need distinct treatment

**Where:** `src/pages/GoogleMaps.jsx:21–25,33–35,91`; `src/pages/NoPage.jsx:1–8`.<br>
**Evidence:** Loading is a plain paragraph. The component does not use a loader error state, and no-report selection has no explanatory UI. The 404 route offers no recovery link. Error paths were assessed in source, not induced against the live service.

**Fix:** Keep a stable map-sized loading surface with a status message. Add a recoverable map failure state, an explicit no-reports state, and a return-to-map link on 404. Where feasible, keep the report list usable when the basemap fails.

**Acceptance:** Slow loading, failed map initialization, an empty state, and an invalid URL each explain what happened and offer an appropriate next step. A failure cannot leave an indefinite loading message.

### P2 — Selected-marker styling does not match the component

**Where:** `src/pages/components/FootMarker.jsx:18–32`; `src/assets/sighting-marker.css:41–61`.<br>
**Evidence:** The component applies `selected` to `.bf-marker-wrap`, but the stylesheet expects `.bf-marker-icon.selected`. The image also has `pointerEvents: 'none'`, while hover styling targets the image. The intended selected icon treatment is not reliably connected to the rendered element.

**Fix:** Target wrapper state consistently and use a clear outline or modest size change to identify selection. Include focus-visible treatment. Keep hit areas comfortable without enlarging the artwork excessively or obscuring nearby reports.

**Acceptance:** Default, focused, and selected markers are visibly distinct; tap and keyboard activation open the same report; selection remains recognizable over light and dark map regions.

## Hallmark anti-pattern audit

### Critical — Inter-everywhere (the rule also covers Roboto)

**Where:** `src/index.css:2,47–48`; `src/pages/components/HiddenMenu.jsx:85–103`; `src/pages/About.jsx:41–45,78–80`.<br>
**Tell:** The rendered interface uses MUI's default type stack despite a declared Rufina/Raleway pairing. This is a Hallmark taste severity, not a functional blocker.<br>
**Fix:** Connect the existing font roles to a shared MUI theme; use Rufina selectively for content headings and Raleway for controls and body copy, then verify legibility and font loading. Keep dense map labels compact.

### Major — Centred everything

**Where:** `src/App.css:6–12`; `src/pages/components/SightingDetails.jsx:28–40`; `src/pages/About.jsx:40–73`.<br>
**Tell:** Root-level centering leaks into data presentation and centers the entire About introduction. The report popup demonstrates the readability cost.<br>
**Fix:** Scope centering to intentional elements; left-align report fields, the About title, and introductory copy.

### Major — Mid-render token improvisation / fragmented tokens

**Where:** `src/index.css:35–72,89–120`; `src/assets/sighting-marker.css:1–35`.<br>
**Tell:** Green/gold tokens coexist with raw purple links, hard-coded dark popups, white text, and default MUI blue. This is existing style fragmentation, not evidence of drift from a previously locked Hallmark theme.<br>
**Fix:** Put semantic surface, text, border, focus, and selection roles in one theme; make both MUI and custom marker components consume it.

### Major — Layout-property animation

**Where:** `src/pages/components/HiddenMenu.jsx:34–61`.<br>
**Tell:** Drawer transitions animate margins and widths, repeatedly changing the available map area. This corresponds to Hallmark slop-test gate 14.<br>
**Fix:** Animate an overlay transform where appropriate, keep map dimensions stable, and disable spatial motion under reduced-motion preferences.

### Minor — Arbitrary z-index

**Where:** `src/pages/components/FootMarker.jsx:18`.<br>
**Tell:** Selected markers use `999` without a documented layer policy, analogous to Hallmark's `z-index: 9999` tell.<br>
**Fix:** Define named marker priorities, separate from document-level drawer and panel stacking; do not assume Google Maps stacking shares the page's CSS scale.

**Structural check:** The app does not use the centered hero → three feature cards → CTA template. A full-height map is appropriate here. No Hallmark stamp mismatch was found. The single Paper surfaces on informational pages are not card-in-card nesting. There is no reason to replace the map structure merely to create variety.

**Hallmark summary: 1 critical · 3 major · 1 minor.** The visual layer feels like a default component library; the map-centric structure is specific to the product and worth preserving.

## Proposed layout and visual system

| Surface | Desktop | Mobile |
| --- | --- | --- |
| App header | Compact identity and navigation; visible route state | Compact identity and menu opener; overlay navigation |
| Exploration controls | Named state selector and real coverage count above the map | Full-width selector; count immediately below |
| Results | Narrow report list next to the dominant map | Switch between map and list without losing state |
| Selected report | Stable detail panel; map remains usable | Bottom sheet with bounded height and internal scrolling |
| About | Left-aligned introduction; current capabilities, mission, roadmap, author | Smaller heading and shorter first-screen introduction; same content order |
| Submission unavailable | Brief status and map action | Same structure, comfortably sized action |
| Support | Existing focused explanation and external donation link | Same; add a direct map return link |

Use the existing forest-green family as the primary identity color, warm neutral surfaces for reading, and gold sparingly for selection if it remains distinguishable over the basemap. Treat these as proposals, not an approved rebrand. Keep provider attribution visible. Avoid adding decorative forest textures beneath controls.

Suggested starting dimensions: 16 px body text; 14 px metadata; 28–32 px mobile content headings; 40–44 px desktop content headings; approximately 60–70 characters per line for long prose; 44 px interaction targets where feasible. Use the existing MUI spacing scale and semantic tokens rather than unrelated component-specific values. Measure contrast on the rendered map and panel backgrounds before approving the palette.

On About, reduce the dominance of fundraising in the opening screen so the project's purpose and current functionality lead. Preserve the donation route and author perspective. Represent section headings as `h2` elements rather than jumping from `h1` to `h5`. On narrow screens, fix flex-item minimum sizing and title wrapping: the 320 px view showed horizontal scrolling even with navigation closed. Also correct the browser title spelling in `index.html:8` from “Mapping Sasqautch” to “Mapping Sasquatch.”

## Implementation order and completion checks

**Pass 1 — Restore navigation and clarity.** Change `HiddenMenu.jsx`, `GoogleMaps.jsx`, `Report.jsx`, `NoPage.jsx`, and the relevant About layout rules: mobile overlay, active route, named state input, truthful coverage, useful status/recovery actions, and narrow-width containment.

**Pass 2 — Make reports readable.** Update `SightingDetails.jsx`, `FootMarker.jsx`, `GoogleMaps.jsx`, and `sighting-marker.css`; add reusable report panel/list and clustering components. Preserve existing routes and source links. Cluster all mappable records in the selected state; paginate or virtualize the list independently without limiting cluster membership.

**Pass 3 — Unify presentation.** Connect existing tokens through a MUI theme, scope global CSS, align content headings, fix heading semantics and the browser title, then refine About and support. No component-tree replacement is required.

Before considering the fixes complete:

- Check every route and open/closed navigation at 320, 375, 414, 768, and desktop widths; no horizontal page scrolling or clipped actions.
- Exercise initial selection, state changes, empty results, a state exceeding 100 reports, the longest title, and markers near map edges.
- Test keyboard entry, visible focus, state selection, report opening/closing, focus return, and route indication.
- Check loading, failure/retry, invalid routes, reduced motion, and text enlargement.
- Verify dates, totals, source attribution, and current/planned capability labels against actual data and reachable functionality.
- Measure text and control contrast; keep map attribution and essential provider controls unobstructed.

This review identifies **7 usability findings** plus **5 Hallmark findings**. The recommended first delivery is a usable mobile menu, an explicit state-selection flow, honest coverage counts, and readable report details.

## Follow-up: clustering and more distinctive interactions

**Proposal added September 14, 2026.** These refine the recommendations; they are not implemented features.

### Clusters are the preferred coverage fix

A fresh inspection of `data/BFRO-reports-states-map.json` found **4,396 records across 50 state groups**, with **12 groups exceeding the current 100-record cap**. Washington has 636 records. These are record counts, not independently verified encounters or counts of valid map locations.

The same inspection found **10 records with missing, nonnumeric, or out-of-range coordinates**, plus **40 groups of records sharing exact coordinate pairs**, with up to three records at one pair. Coordinate validation here checks numeric ranges only, not geographic accuracy. These findings make a companion list important: clustering solves map crowding, but a map alone cannot expose every record reliably.

#### Interaction sequence

1. **Choose a state.** Fit its bounds and make the scope visible. Keep state selection in the first implementation; an optional national overview can come later.
2. **See counted groups.** Nearby reports combine into quiet, numbered circles. The number means reports represented, not confidence, sightings per square mile, or a risk score.
3. **Select a cluster.** Zoom to reveal smaller clusters and individual footprint markers. Respect reduced motion and keep the selected-state label visible.
4. **Handle inseparable locations.** At maximum useful zoom, or when all members share a coordinate, open a list of that group's reports. Do not keep zooming or offset markers to imply false locations.
5. **Read a report.** Open the persistent detail panel or mobile sheet. Keep the selected report available even if a later zoom folds its marker into a cluster; visually indicate its containing cluster when feasible.

**Visual treatment:** Reuse forest green, a clear contrasting count, and a restrained outline. Use a few bounded size tiers so large counts do not cover the map. Give keyboard users a name such as “12 reports; zoom to explore.” Use gold for active selection, subject to contrast checks. Avoid animated pulses and red-to-green colors that suggest danger or credibility.

**Count contract:** The cluster input is every valid-coordinate record in the current state and filter scope. List pagination must never truncate that input. Show the full matching record count and separately explain records that cannot be placed on the map; keep those records accessible in the list. If an optional viewport filter is on, label its scope explicitly. Reconcile totals using report records, not the number of cluster badges.

#### Implementation fit

The existing vis.gl map wrapper has an official [Marker Clustering example](https://visgl.github.io/react-google-maps/examples/marker-clustering) using `@googlemaps/markerclusterer`. That is the proposed first implementation: keep the map provider and existing footprint artwork, pass native advanced-marker references to the clusterer, and supply a renderer using the shared design tokens. The package is not currently a direct dependency in this app.

If profiling later shows that creating many underlying marker objects is too expensive, vis.gl also provides a [custom clustering example](https://visgl.github.io/react-google-maps/examples/custom-marker-clustering) using Supercluster with AdvancedMarker components. That offers more control over rendering only the clusters and points needed for the current view. Clustering by itself does not reduce the size of the JSON already imported into the app.

**Verification:** Use Washington to confirm access beyond record 100; test identical coordinates, invalid-coordinate records, state changes, filter changes, and repeated zooming. Confirm that obsolete markers and cluster listeners are removed. Verify count reconciliation independently of list pagination and measure responsiveness on a phone before claiming a performance improvement.

### Complementary ideas, ranked by value

| Idea | What the visitor experiences | Problem addressed | Scope |
| --- | --- | --- | --- |
| **An exploration strip** | One compact row: state selector, actual matching count, and Map/List switch. Before selection, one short instruction explains what to do. | Unclear first action and hidden coverage | First delivery |
| **A report sheet with three positions** | On phones, a collapsed title row, a half-height reading view, and an expanded view. Provide buttons as well as dragging; preserve the map position. | Tiny popups and cramped mobile reading | First delivery; add dragging only after button behavior works |
| **Reports in this area** | An explicit “In this view” toggle narrows the list after panning settles. A scope label makes clear whether counts cover the whole state or the visible area. | Difficulty connecting geography with a browsable list | Next; default to the selected state to avoid surprise filtering |
| **A time-range histogram** | A compact count-by-year chart doubles as a date filter, with accessible start/end inputs and a reset action. Keep unknown dates selectable. | Exploring patterns over time | Next; validate date meaning and precision before grouping |
| **A source-first report header** | Source, report identifier, date, and class are easy to scan; a direct source link follows. Coordinate precision is secondary. | Dense metadata and unclear provenance | First delivery |
| **A two-report comparison tray** | Select two reports and compare their existing date, class, source, and location fields side by side; stack on mobile. | Repeated opening and closing when comparing nearby records | Later, once the list and detail panel are stable |
| **Share this view** | A link restores state, filters, map position, and selected report. Browser Back reverses meaningful exploration steps. | Losing context when sharing or navigating | Next; encode public report IDs and view settings only |

The timeline should describe **report counts**, not imply underlying encounter prevalence. Add behavior filters only when usable structured tags are present; do not silently infer them from report titles. Comparison should expose existing fields without generating unsupported conclusions.

### Keep the first release focused

Implement **clusters + exploration strip + report list/sheet + mobile overlay navigation** together. These form one coherent loop: choose a state, inspect a group, open a report, return to the same map.

Defer the timeline and comparison tray until that loop is comfortable. A density heatmap could eventually be an optional overview, but it is a weaker first solution because visitors need exact counts and access to individual reports. Keep the application's distinctiveness in its footprint markers, field-oriented typography, and useful geographic interactions.

## Follow-up: Fresh, Historical, sources, and time

### Recommended organization

Use **Fresh**, **Historical**, and **All reports** as mutually exclusive time presets. Keep **Sources** as an independent group of checkboxes. This lets a recent BFRO report appear in Fresh while retaining its BFRO attribution; selecting BFRO does not imply that every BFRO record is historical.

The proposed BFRO / John Green / Mangani / Bobbi Short branch is a useful way to browse collections. Label it **Sources & collections**, because collection membership describes where the record comes from, while Fresh/Historical describes when an encounter occurred. A Historical preset can open that group by default, giving archive explorers the tree they expect without duplicating controls under multiple branches.

Proposed initial filter panel:

- **When:** Fresh · Historical · All reports. Show the active date range underneath.
- **Where:** Selected state or region, plus an optional “In this view” toggle.
- **Sources & collections:** BFRO, John Green, Mangani, Bobbi Short, as each collection becomes available.
- **Refine:** Custom dates, date certainty, and later encounter characteristics.

These are proposed collection labels from the discussion, not verified ingestion status or canonical attribution. The currently imported app dataset contains BFRO records only. Do not render the other collections as selectable, empty datasets before importing and validating them; list planned collections separately if useful. Preserve the collection's supplied attribution and spelling when it is integrated.

### What “Fresh” means

**Fresh = encounters dated within the last 365 days**, across the selected sources and geographic scope. Display the actual start and end dates, and evaluate against a declared calendar/time zone so the rolling boundary is consistent. Future-dated records do not enter Fresh.

**Historical = dated encounters before that boundary.** **All reports = every date, including unknown dates.** A custom range changes the active preset label to **Custom** rather than leaving “Fresh” selected with contradictory dates. Switching time presets preserves source and geographic choices; a separate Reset all action clears everything.

Keep **Newly added** as a separate optional view based on when a record first became available in this app. An encounter from 1978 imported today is newly added but historical. A source publication date, when supplied, is a third distinct date. Re-fetching an existing record changes its retrieval timestamp, not its first-added timestamp.

**Current limitation:** Inspection on September 14, 2026 found imported timestamps ranging from November 10, 1869 to March 12, 2025. A literal last-365-days filter on those timestamps would return no records. The existing extraction copies KML `TimeStamp` into a generic `timestamp` field; its precision and meaning need validation before treating it as a reliable encounter date. The source-refresh parser already preserves original date wording instead of inferring an exact day (`scripts/scrape_bfro.py`).

Default to **All reports** for the current dataset. Fresh can remain a visible, honest option with a useful empty state and a one-click route to Historical. An empty Fresh result means no matching records in the available data; it does not establish that no recent encounters were reported elsewhere. Display dataset coverage and refresh information separately from encounter dates.

### Time scrubber: progressive disclosure

Start with the presets. Expand a compact histogram and two-handle range selector only when someone chooses **Custom dates**. Keep the active range readable as text and editable through start/end fields so precise selection does not depend on dragging.

Recommended behavior:

- Zoom the timeline granularity to the selected range: decades for a long archive, years for medium ranges, months for recent exploration. Do not imply finer date precision than the records supply.
- While dragging, update the range label immediately; refresh map clusters and result counts on release or through a throttled update. Preserve map position.
- Keep the histogram based on current geographic/source filters before applying the selected time range, then highlight the selected portion. Otherwise the chart can erase the context the user is trying to explore.
- Give unknown-date records a separate visible count; do not place them in an invented year or at the beginning of the chart.
- Keep year-only and date-range records visibly approximate. Include a separate “Include possible date matches” option for records whose possible date interval overlaps the filter boundary. Show those matches separately in the count; never silently treat a year-only date as January 1.
- Defer animated playback. Manual range selection is more useful initially and avoids suggesting a continuously observed event stream.

### Filter behavior that stays understandable

| Question | Proposed rule |
| --- | --- |
| Can I select multiple sources? | Yes. Combine checked sources with OR; combine source, time, and geography groups with AND. |
| What does a source count mean? | Records from that source matching the current time/geography constraints, calculated independently of whether that source is checked. |
| What happens if every source is unchecked? | Show zero selected sources and an explicit Select all action; never silently reinterpret none as all. |
| Can a record belong to multiple collections? | Yes, retain multiple provenance references. Count the same normalized record once in the result total. Source counts may overlap; explain that they need not sum to the total. |
| What about suspected duplicate reports? | Mark possible relationships for review. Do not automatically collapse similar narratives or count records as unique encounters. |
| What if a filter removes the open report? | State that it is outside the current filters and offer Clear selection or Restore its view. Do not leave an unexplained marker behind. |
| What if there are no results? | Show active constraints and specific recovery actions: All dates, All sources, or Whole state. |
| How do filters relate to clusters? | Filter eligible records first, then cluster valid coordinates. The report list also retains matching records that cannot be mapped. |

### Other useful ways to organize the data

| Dimension | UI idea | Data requirement / restraint |
| --- | --- | --- |
| **Encounter characteristics** | Multi-select filters for visual observation, vocalization, tracks, structures, and other documented characteristics | Use sourced or reviewed structured tags. Keep untagged records visible; distinguish reports from evidence verification. |
| **Location precision** | Small labels such as exact, approximate area, or location withheld, with explanatory text | Preserve source precision. Show supplied uncertainty areas where possible; do not invent a radius. |
| **Source-native classification** | A contextual filter appears when relevant, e.g. BFRO class within BFRO | Keep each source's classification separate; do not imply that unrelated grading systems are equivalent. |
| **Media availability** | “Has audio,” “Has images,” or “Has source document” filters | Enable only when explicit metadata exists; a linked article is not automatically a downloadable evidence file. |
| **Research status** | A secondary option to find records awaiting date, location, or duplicate review | Separate metadata completeness from whether an encounter is credible. Keep internal processing jargon out of the normal browsing view. |
| **Saved views** | Bookmarks that retain region, sources, dates, and filters | Begin with shareable URLs or local bookmarks; no account system is required for the first version. |
| **Source comparison** | Two side-by-side lists or panels for the same region and time range | Start after ingestion and duplicate handling are stable; use counts of records rather than apparent source reliability. |

### Layout and visual hierarchy

**Desktop:** Put When, Where, and Sources in one compact side panel. Give the remaining space to the map; place the range chart along the map's bottom edge when expanded, above attribution and outside essential controls. Keep results and the selected report in the established reading panel rather than opening additional floating cards.

**Mobile:** Show the time preset and a Filter button above the map. Open the detailed controls in a sheet with a result-count preview and one Apply action. Cancel restores the committed filter state. After applying, collapse the sheet and show a concise summary such as “Historical · BFRO · Colorado,” with a named control for editing filters. Open the timeline inside this sheet instead of shrinking the map further.

Cluster badges should keep a consistent count-based design across sources. Identify source membership in the list and detail panel. Giving every archive its own bright marker color would make mixed-source clusters difficult to interpret; reserve stronger color for active selection. Keep “Fresh” as a factual time label with its date range, not a flashing badge.

### Data foundations and delivery order

Before enabling these filters, define a normalized record with a stable app ID, source record ID/URL, collection memberships, raw date wording, encounter-date interval and precision, optional publication date, first-added timestamp, latest retrieval timestamp, and source-supported location precision. Retain provenance during normalization. Deduplication across collections should link or merge only when the evidence supports it.

1. **First:** Clustering, readable details, mobile navigation, source-ready record structure, and All/Fresh/Historical presets once date semantics are checked. Default to All while current coverage is historical.
2. **Next:** Source toggles as each archive is integrated, custom date inputs and timeline, visible unknown/approximate-date handling, and shareable views.
3. **Later:** Structured characteristic filters, media filters, collection comparisons, and review workflows.

This supersedes the earlier suggestion that a timeline must be a later research feature: simple time presets belong in the initial exploration controls; the full scrubber can follow once the underlying dates are trustworthy.
