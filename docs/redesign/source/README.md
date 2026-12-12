# Redesign mockups: source

Everything needed to read or regenerate the mockups in `docs/redesign/`. The scripts read the real
report data from this repo (`public/bfro-reviewed/` and `data/US-States-Polygons-Map.json`), so
counts, dates and places stay true to the data.

## What's here

| Path | What it is |
|------|------------|
| `preview/*.html` | **Start here.** One standalone HTML + CSS page per screen. Open in a browser; they load images from `assets/` and fonts from Google Fonts. |
| `assets/` | Generated SVG basemaps, pins, popovers, and the density layer PNG. |
| `tpl/*.dc.html` | The same screens in design-canvas format, with `@@asset@@` placeholders. |
| `boards.json` | Screen names and sizes. |
| `geo.py` | Data loading, Web Mercator projection, basemap drawing, clustering, date buckets. |
| `pins.py` | Footprint pin shapes and all pin variants. |
| `build.py` | Builds the seven app screens (writes `tpl/`, `assets/`, `boards.json`). |
| `build_sys.py` | Builds the "Pins and markers" and "Foundations" sheets (run by `build.py`). |
| `render.py` | Writes `preview/` and screenshots each screen to `docs/redesign/NN-*.png` at 2x. |

## Rebuild

Needs Python 3 with `numpy` and `Pillow`, and Google Chrome for the screenshots.

```powershell
cd docs/redesign/source
python build.py
python render.py
```

`python render.py Mobile` renders only the boards whose names contain "Mobile". If Chrome isn't at
the Windows default path, set `CHROME` to its location first.

"Today" is fixed at 2026-12-11 in `geo.py` (`TODAY`, `LAST12`, `LAST10`). Change those to move the
"Last 12 months" and "Last 10 years" buckets.

## Notes for building the real app

- The basemaps are drawn stand-ins (US states from the repo's polygons plus hand-traced
  neighbours and water). The real app keeps Google Maps with a custom map style.
- Pin shapes are in `pins.py` (`PIN`, `SOLE`, `TOES`), and colours are listed in `../README.md`.
