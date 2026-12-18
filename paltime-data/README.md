# PalTime city data

The weekly GitHub Actions workflow publishes three artifacts under `v1/`:

- `city.db`: offline multilingual SQLite city index used by current PalTime builds.
- `cities.json.gz`: compatibility catalog for older mobile app builds.
- `timezone.tzf`: serialized IANA time-zone database, updated independently.
- `manifest.json`: schema and data versions plus SHA-256 hashes for each artifact.

The city database is generated from GeoNames city and alternate-name files,
using the supported locales in `tools/locales.json`. Its builder and pinned
build-only dependencies are stored under `tools/`. Source dumps are downloaded
into a temporary GitHub Actions directory and are not committed.

## Source and attribution

- GeoNames city catalogs, `alternateNamesV2`, country names, and administrative-area names.
- Country display names from Unicode CLDR via Babel.
- GeoNames data is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); CLDR uses the Unicode License.
- The mobile app's About / Licenses page and this feed provide attribution.

To reproduce the database locally, install `tools/requirements-city-db.txt` and
run `tools/build_city_db.py` with the six GeoNames input files. See the app
repository's `docs/city-catalog.md` for the command and build details.
