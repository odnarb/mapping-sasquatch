# Mapping Sasquatch

An open-source community project for exploring published Sasquatch encounter reports. Start with a place, follow a marker to the original account and decide for yourself what the report describes.

[Explore the code](src/pages/GoogleMaps.jsx) · [Suggest a correction](https://github.com/odnarb/mapping-sasquatch/issues/new) · [Support public hosting](https://www.gofundme.com/f/help-bring-mapping-sasquatch-online-for-everyone)

## Explore the map

Choose a U.S. state and select a footprint to see the report date, classification, coordinates and source link. The original state map displays up to 100 reports per state. A marker represents a published account. Multiple accounts may describe the same event.

**Looking for the Atlas featured in the fundraiser?** [Preview the work in draft PR #6](https://github.com/odnarb/mapping-sasquatch/pull/6). That branch adds place search, seasonal comparisons, a separate Bobbie Short catalog and personal report drafts. Its [setup instructions](https://github.com/odnarb/mapping-sasquatch/blob/codex/atlas-reports-and-source-watch/README.md) differ from the steps below.

## Help the community

- **Check a source.** If a date, location or attribution looks wrong, [open an issue](https://github.com/odnarb/mapping-sasquatch/issues/new) with the public report link, the discrepancy and a source for the correction.
- **Improve the map.** Try a state you know. Tell us where markers are difficult to select, or suggest a filter that would help you compare accounts. Small pull requests are welcome.
- **Protect witnesses.** GitHub issues are public. Keep private accounts, contact details and sensitive locations out of GitHub issues.

### Optional hosting support

[Help bring Mapping Sasquatch online for everyone](https://www.gofundme.com/f/help-bring-mapping-sasquatch-online-for-everyone). Contributions help cover hosting and map services so people can explore the collection without installing the software. You can run the project locally, check sources and contribute without donating.

## Current Features
- Google Maps–based encounter map
- Clickable markers with report details
- Early-stage behavior tagging
- Open data (stored locally / in-repo for now)

## Roadmap (high level)
- Behavior profiles & visualizations
- Region-based behavior analysis
- Improved submission & follow-up flow
- Optional cloud backend (later)

## Local setup

Use a recent Node.js LTS release with npm, Git and tar. A version manager such as [nvm](https://github.com/nvm-sh/nvm) is optional.

---

## Google Maps Setup (Required)

This project uses the **Google Maps JavaScript API**.  
You must create a Google Maps API key and enable the Maps API for the app to run correctly.

### 1) Create a Google Maps API key

1. Choose a project in the [Google Cloud console](https://console.cloud.google.com/) and check that billing is enabled.
2. Enable the **Maps JavaScript API** under **APIs & Services → Library**.
3. Create a browser key under **Credentials**. Restrict it to the Maps JavaScript API and the websites you use for development, such as `http://localhost:5173/*`.

### 2) Configure environment variables

Create `.env.local` at the root of the cloned repository.

```env
VITE_GOOGLE_MAPS_API_KEY=YOUR_API_KEY_HERE
```

Keep `.env.local` out of Git. Vite includes browser keys in the client build, so use the key restrictions above. Restart Vite after editing the file.

## Common issues

- **Blank map** — Check the key, billing, enabled API and allowed origin. The port must match the address Vite printed.
- **Missing report files** — On the original state map, extract `data.tar` from the root of the repository before starting Vite.

## Running locally

```bash
git clone https://github.com/odnarb/mapping-sasquatch
cd mapping-sasquatch
tar xvf data.tar
npm install
npm run dev
```

Then open http://localhost:5173
 (or whatever port).

## Data

No private submissions are stored here

## Contributing

For a map change, include the state and clicks needed to reproduce it, along with the result you expected. Run `npm run lint` and `npm run build` before submitting a pull request.

## Sources and license

The [GPL-3.0 license](LICENSE) covers the project code. Consult the original collections for attribution and reuse terms for their reports.

## Credits
BFRO, KMZ data
Bobbie Short, other sightings (yet to be utilized)