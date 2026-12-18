# PalTime city data

`v1/cities.json.gz` and `v1/timezone.tzf` are generated data used by PalTime. The weekly GitHub Actions workflow downloads the source files from GeoNames, fetches the latest timezone package from pub.dev, and publishes a new version only when the normalized catalog or timezone database changes.

## Source and attribution

- GeoNames `cities5000.zip`, `countryInfo.txt`, and `admin1CodesASCII.txt`
- The latest `timezone` package on [pub.dev](https://pub.dev/packages/timezone), containing IANA tzdb data.
- Data license: [Creative Commons Attribution 4.0](https://creativecommons.org/licenses/by/4.0/)
- Source: [GeoNames](https://www.geonames.org/)
- The generated catalog is an adapted subset. It keeps populated places with an IANA time zone, sorts them by population, then keeps only app fields and up to 10 alternate names per city.

## Generated files

- `v1/cities.json.gz`: gzip-compressed UTF-8 JSON sorted by population descending.
- `v1/manifest.json`: content hash and data version used by the app updater.
- `v1/timezone.tzf`: serialized timezone database; the app activates a downloaded version on next launch.

To regenerate locally, see `tools/build_city_catalog.py` and provide the three source files listed above.

For the mobile app's manifest checks, hash validation, and sync cadence, see [`docs/city-data-updates.md`](../docs/city-data-updates.md).
