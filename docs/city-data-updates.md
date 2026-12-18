# City data release and mobile synchronization

This document describes the two update steps for PalTime's city database and time-zone rules: publishing data from GitHub, then fetching it from a running app.

## 1. GitHub publishes the data feed

The workflow is [`update-paltime-city-data.yml`](https://github.com/jurassiclab2000-pixel/jurassiclab2000-pixel.github.io/blob/main/.github/workflows/update-paltime-city-data.yml). It runs every Monday at **04:17 UTC** and can also be started manually with `workflow_dispatch`.

For each run, it:

1. Downloads GeoNames city, alternate-name, country, and administrative-area source files.
2. Installs the pinned Python build dependencies and builds the localized SQLite city database from `tools/locales.json`, including the source/version metadata.
3. Fetches the latest `timezone` package's serialized IANA time-zone database independently of the city database build.
4. Writes `manifest.json` with a schema version, city data version, tzdb version, and SHA-256 hashes for both files.
5. Commits and pushes the database, timezone file, and manifest to the Pages repository's default branch only when generated output changes.

GitHub Pages then serves the feed at:

- Manifest: `https://jurassiclab2000-pixel.github.io/paltime-data/v1/manifest.json`
- City database: `https://jurassiclab2000-pixel.github.io/paltime-data/v1/city.db`
- Time zones: `https://jurassiclab2000-pixel.github.io/paltime-data/v1/timezone.tzf`

The Pages workflow keeps publishing `cities.json.gz` for older app builds and
also publishes the multilingual database at `city.db`. The database entry is
`files.cityDb` in the manifest; it has its own SHA-256 hash. Time-zone data
remains a separate `files.timezone` entry and can update independently.

The workflow needs Actions to be enabled, `contents: write` permission, and permission for the Actions token to push to the default branch. GitHub Pages must continue publishing the repository's default branch and root directory.

## 2. The mobile app checks for updates

On each cold app start, PalTime launches the update check in the background after `runApp`. It checks at most once per **24 hours**. This is a launch-time check, not a background task: leaving the app open does not trigger a check later, and an app that is not opened cannot sync.

The app stores the last check time and the last accepted version in its application-support `world_clock_data` directory. The manifest's `cityDataVersion` and `tzdbVersion` are combined and compared with the locally stored version. If they match, the app does not download either data file.

If the version differs, the app downloads the city database and time-zone database. It verifies each SHA-256 hash before using the data, then checks the SQLite schema version, required tables, supported locale names, and that each included city has an English name and valid time-zone ID. It writes accepted files atomically and records the new version last, so an incomplete download is not marked as successful.

The city repository opens the verified cached SQLite database when available, otherwise it copies and opens the bundled database. It keeps one read-only connection for the session. Time-zone data downloaded during a session is activated on the next cold app start; city data already opened also remains in use for that session.

The app writes its 24-hour check timestamp before making the network request. If the request or validation fails, the bundled or last cached data continues to work, and the next automatic attempt is after the 24-hour interval. A failed attempt does not overwrite the accepted data version.

## When does it become operational?

Merging the Pages change to the default branch makes the feed and scheduled workflow eligible to operate. The first scheduled run is the next Monday at 04:17 UTC, unless someone starts it manually sooner. The feed becomes available through Pages after that branch update is published.

The mobile app needs a released build containing the SQLite-aware updater to
consume `city.db`. Older app builds continue using the published JSON catalog.
Once a compatible build is installed, it checks the feed at its next eligible
cold start, provided it has internet access.
