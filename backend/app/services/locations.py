"""Location normalisation for preferences and jobs. Small built-in gazetteer, no network."""

import re

from app.models.preferences import Location

# city -> (display, country_code)
CITIES: dict[str, tuple[str, str]] = {
    "bangalore": ("Bangalore", "IN"),
    "bengaluru": ("Bangalore", "IN"),
    "mumbai": ("Mumbai", "IN"),
    "bombay": ("Mumbai", "IN"),
    "delhi": ("Delhi", "IN"),
    "new delhi": ("Delhi", "IN"),
    "gurgaon": ("Gurugram", "IN"),
    "gurugram": ("Gurugram", "IN"),
    "noida": ("Noida", "IN"),
    "hyderabad": ("Hyderabad", "IN"),
    "chennai": ("Chennai", "IN"),
    "pune": ("Pune", "IN"),
    "kolkata": ("Kolkata", "IN"),
    "ahmedabad": ("Ahmedabad", "IN"),
    "kochi": ("Kochi", "IN"),
    "mysore": ("Mysore", "IN"),
    "mysuru": ("Mysore", "IN"),
    "jaipur": ("Jaipur", "IN"),
    "london": ("London", "GB"),
    "manchester": ("Manchester", "GB"),
    "edinburgh": ("Edinburgh", "GB"),
    "dublin": ("Dublin", "IE"),
    "berlin": ("Berlin", "DE"),
    "munich": ("Munich", "DE"),
    "hamburg": ("Hamburg", "DE"),
    "frankfurt": ("Frankfurt", "DE"),
    "amsterdam": ("Amsterdam", "NL"),
    "paris": ("Paris", "FR"),
    "madrid": ("Madrid", "ES"),
    "barcelona": ("Barcelona", "ES"),
    "lisbon": ("Lisbon", "PT"),
    "stockholm": ("Stockholm", "SE"),
    "copenhagen": ("Copenhagen", "DK"),
    "zurich": ("Zurich", "CH"),
    "warsaw": ("Warsaw", "PL"),
    "milan": ("Milan", "IT"),
    "new york": ("New York", "US"),
    "nyc": ("New York", "US"),
    "san francisco": ("San Francisco", "US"),
    "sf": ("San Francisco", "US"),
    "seattle": ("Seattle", "US"),
    "austin": ("Austin", "US"),
    "boston": ("Boston", "US"),
    "chicago": ("Chicago", "US"),
    "los angeles": ("Los Angeles", "US"),
    "toronto": ("Toronto", "CA"),
    "vancouver": ("Vancouver", "CA"),
    "singapore": ("Singapore", "SG"),
    "dubai": ("Dubai", "AE"),
    "sydney": ("Sydney", "AU"),
    "melbourne": ("Melbourne", "AU"),
    "tokyo": ("Tokyo", "JP"),
}
COUNTRIES: dict[str, tuple[str, str]] = {
    "india": ("India", "IN"),
    "in": ("India", "IN"),
    "united states": ("United States", "US"),
    "usa": ("United States", "US"),
    "us": ("United States", "US"),
    "united kingdom": ("United Kingdom", "GB"),
    "uk": ("United Kingdom", "GB"),
    "gb": ("United Kingdom", "GB"),
    "germany": ("Germany", "DE"),
    "de": ("Germany", "DE"),
    "netherlands": ("Netherlands", "NL"),
    "nl": ("Netherlands", "NL"),
    "france": ("France", "FR"),
    "ireland": ("Ireland", "IE"),
    "spain": ("Spain", "ES"),
    "portugal": ("Portugal", "PT"),
    "canada": ("Canada", "CA"),
    "singapore": ("Singapore", "SG"),
    "australia": ("Australia", "AU"),
    "uae": ("United Arab Emirates", "AE"),
    "sweden": ("Sweden", "SE"),
    "poland": ("Poland", "PL"),
    "switzerland": ("Switzerland", "CH"),
    "italy": ("Italy", "IT"),
    "japan": ("Japan", "JP"),
}
REGIONS = {
    "europe": "EU",
    "eu": "EU",
    "emea": "EMEA",
    "apac": "APAC",
    "asia": "APAC",
    "americas": "AMER",
    "north america": "AMER",
    "india": "IN",
    "us": "US",
}
EU_COUNTRIES = {"DE", "NL", "FR", "IE", "ES", "PT", "SE", "DK", "PL", "IT", "BE", "AT", "FI", "CZ"}
EMEA_EXTRA = {"GB", "CH", "AE", "NO"}


def _key(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip().lower())


def normalize_location(raw: str | Location) -> Location:
    if isinstance(raw, Location):
        if raw.kind != "city" or raw.city or raw.country_code:
            return raw
        raw = raw.label
    text = _key(raw)
    text = text.replace("·", " ").replace("—", " ").replace("-", " ")
    text = re.sub(r"\s+", " ", text)
    if text in {"remote", "remote global", "anywhere", "worldwide", "global remote"}:
        return Location(label="Remote · global", kind="remote_global")
    m = re.match(r"^remote (?:in |within )?\(?([a-z ]+)\)?$", text) or re.match(
        r"^([a-z ]+) remote$", text
    )
    if m:
        region_key = m.group(1).strip()
        if region_key in REGIONS:
            region = REGIONS[region_key]
            is_country = region in {c for _, c in COUNTRIES.values()}
            return Location(
                label=f"Remote · {_country_name(region) if is_country else region}",
                kind="remote_region",
                region=region,
                country_code=region if is_country else None,
            )
        if region_key in COUNTRIES:
            name, code = COUNTRIES[region_key]
            return Location(
                label=f"Remote · {name}", kind="remote_region", region=code, country_code=code
            )
    first = text.split(",")[0].strip()
    if first in CITIES:
        city, code = CITIES[first]
        return Location(label=city, city=city, country_code=code, kind="city")
    if text in COUNTRIES:
        name, code = COUNTRIES[text]
        return Location(label=name, country_code=code, kind="country")
    return Location(
        label=raw.strip() if isinstance(raw, str) else raw,
        kind="city",
        city=raw.strip().split(",")[0] if isinstance(raw, str) else None,
    )


def _country_name(code: str) -> str:
    for name, c in COUNTRIES.values():
        if c == code:
            return name
    return code


def country_in_region(country_code: str | None, region: str | None) -> bool:
    if not country_code or not region:
        return False
    if region == country_code:
        return True
    if region == "EU":
        return country_code in EU_COUNTRIES
    if region == "EMEA":
        return country_code in EU_COUNTRIES | EMEA_EXTRA
    if region == "AMER":
        return country_code in {"US", "CA", "MX", "BR"}
    if region == "APAC":
        return country_code in {"IN", "SG", "AU", "JP", "NZ", "HK"}
    return False


def suggestions() -> list[str]:
    seen: dict[str, None] = {"Remote · global": None}
    for city, _ in CITIES.values():
        seen[city] = None
    return list(seen)
