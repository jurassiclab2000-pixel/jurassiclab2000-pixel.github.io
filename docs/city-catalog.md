# Multilingual city database

The add-city picker is shared by the world clock home page and time card. Its
offline search index and localized display names are built into
`assets/city.db`; the same database is published through the PalTime GitHub
Pages data feed for updates between app releases.

## Data and build

The builder reads GeoNames `cities15000`, `cities5000`, `cities1000`,
`alternateNamesV2`, country and administrative-area data. It includes cities
with at least 100,000 residents, national capitals, and the most populous
available place for each time zone represented by GeoNames. Display-name
locales are configured in `tools/locales.json` and track the app's currently
supported languages: English, Traditional and Simplified Chinese, Japanese,
Korean, Spanish, French, German, and Portuguese.

The builder indexes official names, supported-language alternate names,
pinyin, Japanese readings, curated aliases, abbreviations, and IANA time-zone
strings. `tools/build_city_db.py` also generates the Traditional-to-Simplified
normalization table used by Dart. Search does not depend on network access.

Inputs are licensed GeoNames data (CC BY 4.0); country names use Unicode CLDR.
The app's About / Licenses page and the published feed must attribute GeoNames
and CLDR. OpenCC, pypinyin, and pykakasi are build-time tools; only generated
data is shipped.

## Local build

Install the pinned build dependencies and download the GeoNames source files to
a local cache (do not commit the source dumps). Then run:

```sh
python3 -m pip install -r tools/requirements.txt
python3 tools/build_city_db.py \
  --cities15000 /path/to/cities15000.txt \
  --cities5000 /path/to/cities5000.txt \
  --cities1000 /path/to/cities1000.txt \
  --alternates /path/to/alternateNamesV2.txt \
  --countries /path/to/countryInfo.txt \
  --admin1 /path/to/admin1CodesASCII.txt \
  --out assets/city.db
```

The script writes the SQLite database and generated Dart normalization table.
The same build step belongs in the GitHub data-feed workflow so its published
`city.db`, manifest version, and SHA-256 hash stay in sync.
