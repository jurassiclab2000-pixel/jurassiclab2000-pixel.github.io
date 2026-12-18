#!/usr/bin/env python3
"""Build PalTime's compact city catalog from GeoNames cities5000.txt."""

import argparse
import gzip
import json
from pathlib import Path


def read_country_names(path: Path) -> dict[str, str]:
    result = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        fields = line.split("\t")
        if len(fields) > 4 and fields[0]:
            result[fields[0]] = fields[4]
    return result


def read_admin_names(path: Path) -> dict[str, str]:
    result = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        fields = line.split("\t")
        if len(fields) > 1 and fields[0]:
            result[fields[0]] = fields[1]
    return result


def build(
    source: Path, countries_path: Path, admin_path: Path, alias_limit: int
) -> list[dict]:
    countries = read_country_names(countries_path)
    admin_names = read_admin_names(admin_path)
    cities = []
    seen_ids = set()
    for line in source.read_text(encoding="utf-8").splitlines():
        fields = line.split("\t")
        if len(fields) < 19:
            continue
        (geoname_id, name, ascii_name, raw_aliases, latitude, longitude,
         feature_class, feature_code, country_code, _cc2, admin1, *_rest) = fields
        # GeoNames cities5000 should be populated places; keep the guard so an
        # unexpected source format cannot publish geographical features as cities.
        timezone = fields[17].strip()
        if (
            feature_class != "P"
            or not country_code
            or not name
            or not geoname_id
            or not timezone
        ):
            continue
        try:
            population = int(fields[14] or "0")
        except ValueError:
            continue
        if geoname_id in seen_ids:
            continue
        seen_ids.add(geoname_id)
        aliases = []
        alias_keys = set()
        for alias in [ascii_name, *raw_aliases.split(",")]:
            if len(aliases) >= alias_limit:
                break
            alias = alias.strip()
            key = alias.casefold()
            if (
                alias
                and len(alias) <= 120
                and key != name.casefold()
                and key not in alias_keys
            ):
                aliases.append(alias)
                alias_keys.add(key)
        admin_name = admin_names.get(f"{country_code}.{admin1}", "") if admin1 else ""
        city = {
            "name": name,
            "countryCode": country_code,
            "countryName": countries.get(country_code, country_code),
            "timezone": timezone,
        }
        if admin_name:
            city["adminName"] = admin_name
        if aliases:
            city["aliases"] = aliases
        cities.append((population, name.casefold(), int(geoname_id), city))
    if len(cities) < 10000:
        raise ValueError(
            f"Source produced only {len(cities):,} cities; refusing to publish"
        )
    cities.sort(key=lambda item: (-item[0], item[1], item[2]))
    return [item[3] for item in cities]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True, help="Extracted GeoNames cities5000.txt")
    parser.add_argument("--countries", type=Path, required=True, help="GeoNames countryInfo.txt")
    parser.add_argument("--admin1", type=Path, required=True, help="GeoNames admin1CodesASCII.txt")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--alias-limit", type=int, default=10)
    args = parser.parse_args()
    if args.alias_limit < 0:
        parser.error("--alias-limit must be zero or greater")
    cities = build(args.source, args.countries, args.admin1, args.alias_limit)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(cities, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if args.output.suffix == ".gz":
        args.output.write_bytes(gzip.compress(raw, compresslevel=9, mtime=0))
    else:
        args.output.write_bytes(raw + b"\n")
    print(f"Wrote {len(cities):,} unique cities ({args.output.stat().st_size:,} bytes) to {args.output}")


if __name__ == "__main__":
    main()
