# Redesign proposal: one panel, one map

Mockups for a simpler, map-first Mapping Sasquatch. Every count, date and place in them comes from
`public/bfro-reviewed/index.json` and the report files. Nothing is invented. Each screen is also
available as plain HTML, with the scripts that generate it, in [`source/`](source/README.md).

| # | Screen | What it shows |
|---|--------|---------------|
| 01 | Desktop · Explore | Full-bleed map, one floating panel (search, 3 chips, results), time strip with real per-year histogram |
| 02 | Desktop · Report open | Same panel switches to the report (#78920, Plain WA); gold-rimmed selected pin; nearby reports |
| 03 | Desktop · Filters | Panel switches to filters; Washington + last 10 years + Class A/B = 64 reports (56 on the map) |
| 04 | Mobile · Explore | Search pill + chips on top, bottom sheet at peek height |
| 05 | Mobile · Report | Report in a half-height sheet over the zoomed map |
| 06 | Mobile · Filters | Full sheet with sticky "Show 64 reports" |
| 07 | Mobile · List | Sheet pulled to full height as a list |
| 08 | Pins and markers | Pin set, group (cluster) tiers, zoom behaviour, light/dark, popovers, map key, density layer |
| 09 | Foundations | Colour, type and core components |

## The idea

1. **The map never leaves.** One left panel (384 px) has three modes (Results, Report, Filters) and the map
   stays behind it. On mobile the same three modes live in a bottom sheet (peek / half / full).
2. **Three chips cover most filtering:** class, season, and "Filters" for the rest (state, county,
   sources and collections, map status). Time is its own strip on the map, with presets
   (All time / Last 12 months / Last 10 years / Older than 10 years / Custom) and a histogram you can brush.
3. **Honest counts.** The panel says how many match, how many are on the map and how many are
   list-only, so the 1,138 reports without usable locations don't vanish. Undated reports
   (653) stay in "All time" and the strip says so.
4. **Groups instead of the 100-per-state cap.** Clusters show their count, and their ring shows the
   Class A / Class B mix. They break apart into pins as you zoom in.

## Pins

- Footprint teardrop. **Class A** is solid forest, **Class B** is a white fill with a forest outline, **Class C** is dashed grey.
- **Older than 10 years** fades. **Last 12 months** gets a rust dot. **Gold is used only for the selected pin.**
- Pins that share one exact point get a count badge and open as a short list.
- Dark-map variants keep the same shapes with lighter fills.

## Colour and type

Forest 900 `#16302A`, Forest 700 `#24493E`, Sage 300 `#A9C4B5`, Sage 50 `#E3ECE6`,
Gold `#F2B33D` (selection only), Rust `#C2562E` (recent), Ink `#1E2723`, Muted `#5B6660`,
Paper `#FBFAF6`, map Land `#EFEEE7`, Water `#C9D9DF`, Night land `#1B2521`.

Rufina for titles and witness quotes. Source Sans 3 for the UI and counts (tabular figures).
Today the site declares Rufina and Raleway but MUI renders Roboto, so the theme's `typography`
needs to set the families explicitly.

## Notes for building it

- Basemaps in the mockups are hand-drawn stand-ins. The real app keeps Google Maps with a custom
  map style (land/water/roads above), and `@googlemaps/markerclusterer` or Supercluster for groups.
- Counts in the mockups use 2026-12-11 as "today" (last 12 months ≥ 2025-12-11, last 10 years ≥ 2016-12-11).
- See `../design-review.md` for the review these designs answer.
