# City data release and mobile synchronization

This document describes the two update steps for PalTime's city catalog and time-zone rules: publishing data from GitHub, then fetching it from a running app.

## 1. GitHub publishes the data feed

The workflow is [`update-paltime-city-data.yml`](https://github.com/jurassiclab2000-pixel/jurassiclab2000-pixel.github.io/blob/main/.github/workflows/update-paltime-city-data.yml). It runs every Monday at **04:17 UTC** and can also be started manually with `workflow_dispatch`.

For each run, it:

1. Downloads GeoNames `cities5000.zip`, country names, and first-level administrative-area names.
2. Generates the city catalog, sorts cities by population, keeps the fields used by the app, and includes up to 10 alternate names per city.
3. Gzip-compresses the catalog and fetches the latest `timezone` package's serialized IANA time-zone database.
4. Writes `manifest.json` with a SHA-256 hash for each file and the data versions.
5. Commits and pushes to the Pages repository's default branch only when the catalog or time-zone file changed.

GitHub Pages then serves the feed at:

- Manifest: `https://jurassiclab2000-pixel.github.io/paltime-data/v1/manifest.json`
- Cities: `https://jurassiclab2000-pixel.github.io/paltime-data/v1/cities.json.gz`
- Time zones: `https://jurassiclab2000-pixel.github.io/paltime-data/v1/timezone.tzf`

The workflow needs Actions to be enabled, `contents: write` permission, and permission for the Actions token to push to the default branch. GitHub Pages must continue publishing the repository's default branch and root directory.

## 2. The mobile app checks for updates

On each cold app start, PalTime launches the update check in the background after `runApp`. It checks at most once per **24 hours**. This is a launch-time check, not a background task: leaving the app open does not trigger a check later, and an app that is not opened cannot sync.

The app stores the last check time and the last accepted version in its application-support `world_clock_data` directory. The manifest's `cityDataVersion` and `tzdbVersion` are combined and compared with the locally stored version. If they match, the app does not download either data file.

If the version differs, the app downloads the city catalog and time-zone database. It verifies each SHA-256 hash before using the data. For the city catalog, it then decompresses gzip, checks that there are at least 10,000 rows, and checks that every row has a name, country code, and time-zone ID. It writes accepted files atomically and records the new version last, so an incomplete download is not marked as successful.

The city repository prefers a cached compressed catalog, then a legacy uncompressed cache, then the gzip catalog bundled with the app. It decompresses and parses the catalog when first loaded in a session, then keeps the parsed list in memory. Time-zone data downloaded during a session is activated on the next cold app start; city data already parsed into memory also remains in use for that session.

The app writes its 24-hour check timestamp before making the network request. If the request or validation fails, the bundled or last cached data continues to work, and the next automatic attempt is after the 24-hour interval. A failed attempt does not overwrite the accepted data version.

## When does it become operational?

Merging the Pages change to the default branch makes the feed and scheduled workflow eligible to operate. The first scheduled run is the next Monday at 04:17 UTC, unless someone starts it manually sooner. The feed becomes available through Pages after that branch update is published.

The mobile app also needs a released build containing the gzip-aware updater. An older installed build that only understands uncompressed city JSON cannot consume the compressed city file. Once a compatible build is installed, it checks the feed at its next eligible cold start, provided it has internet access.
