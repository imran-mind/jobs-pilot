"""Normalisation helpers shared by every job source connector (docs/job-sources.md).

Pure functions, no I/O: HTML → text, title/company keys, location + work mode parsing,
salary parsing, content hash and dedupe fingerprint.
"""

import hashlib
import html
import re
from datetime import UTC, datetime
from html.parser import HTMLParser

from app.models.job import JobLocation, Money, NormalizedJob, SalaryPeriod, WorkModeOrUnknown
from app.services.locations import CITIES, COUNTRIES, REGIONS

# ---------------------------------------------------------------- HTML → text

_BLOCK_TAGS = {"p", "div", "br", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "tr", "section"}


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style"}:
            self._skip += 1
        elif tag == "li":
            self.parts.append("\n• ")
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style"}:
            self._skip = max(0, self._skip - 1)
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


def html_to_text(value: str | None) -> str:
    """Plain text from (possibly entity-escaped) HTML. Lists keep "• " bullets."""
    if not value:
        return ""
    raw = value
    if "&lt;" in raw and "<" not in raw:  # Greenhouse returns escaped HTML
        raw = html.unescape(raw)
    parser = _TextExtractor()
    parser.feed(raw)
    parser.close()
    text = "".join(parser.parts).replace("\xa0", " ")
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.splitlines()]
    out: list[str] = []
    for ln in lines:
        if ln in {"", "•"}:
            if out and out[-1] != "":
                out.append("")
            continue
        out.append(ln)
    return "\n".join(out).strip()


# ---------------------------------------------------------------- titles and companies

_TITLE_ABBREV = [
    (r"\bsr\.?(?=\s|$)", "Senior"),
    (r"\bjr\.?(?=\s|$)", "Junior"),
    (r"\bswe\b", "Software Engineer"),
    (r"\bsde\b", "SDE"),
    (r"\bengg?\.?(?=\s|$)", "Engineer"),
    (r"\bmgr\.?(?=\s|$)", "Manager"),
    (r"\bdev\b", "Developer"),
]
_TITLE_NOISE = [
    r"\((?:m|f|w|d|x|all genders?)(?:\s*/\s*(?:m|f|w|d|x))*\)",  # (m/f/d)
    r"\b(?:urgent(?:ly)?|immediate(?:ly)?)\s+(?:hiring|opening|joiner)s?\b",
    r"\bhiring\b",
    r"\bwfh\b",
    r"#\w+",
    r"\breq(?:uisition)?\s*#?\s*\d+\b",
    r"\bjob\s*id\s*[:#]?\s*\w+\b",
]


def clean_title(title: str) -> str:
    """Display title without noise: '(m/f/d)', 'Urgent hiring', trailing ' - Remote | Pune'."""
    t = html.unescape(title).strip()
    for pat in _TITLE_NOISE:
        t = re.sub(pat, " ", t, flags=re.I)
    # Trailing location / mode suffixes after a separator.
    t = re.sub(r"\s*[-–|,(]\s*(?:remote|hybrid|on-?site|wfh)\b.*$", "", t, flags=re.I)
    for city in sorted({c for c, _ in CITIES.values()}, key=len, reverse=True):
        t = re.sub(rf"\s*[-–|(]\s*{re.escape(city)}\b.*$", "", t, flags=re.I)
    for pat, repl in _TITLE_ABBREV:
        t = re.sub(pat, repl, t, flags=re.I)
    t = re.sub(r"[\s\-–|:,]+$", "", t)
    t = re.sub(r"^\W+", "", t)
    return re.sub(r"\s+", " ", t).strip()


def normalize_title(title: str) -> str:
    """Lowercase comparison key: 'Sr. Backend Engineer (m/f/d)' → 'senior backend engineer'."""
    return re.sub(r"[^a-z0-9+#]+", " ", clean_title(title).lower()).strip()


_COMPANY_SUFFIXES = re.compile(
    r"\b(inc|incorporated|llc|ltd|limited|pvt|private|plc|gmbh|ag|bv|b v|sa|sas|srl|corp|"
    r"corporation|co|company|technologies|technology|labs|software|india|holdings|group)\b\.?",
    re.I,
)


def normalize_company(name: str) -> str:
    s = html.unescape(name).lower().replace("&", " and ")
    s = re.sub(r"\(.*?\)", " ", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    stripped = _COMPANY_SUFFIXES.sub(" ", s)
    stripped = re.sub(r"\s+", " ", stripped).strip()
    return stripped or re.sub(r"\s+", " ", s).strip()


# ---------------------------------------------------------------- locations and work mode

US_STATES = {
    "al", "ak", "az", "ar", "ca", "co", "ct", "de", "fl", "ga", "hi", "id", "il", "in", "ia",
    "ks", "ky", "la", "me", "md", "ma", "mi", "mn", "ms", "mo", "mt", "ne", "nv", "nh", "nj",
    "nm", "ny", "nc", "nd", "oh", "ok", "or", "pa", "ri", "sc", "sd", "tn", "tx", "ut", "vt",
    "va", "wa", "wv", "wi", "wy", "dc",
}  # fmt: skip
INDIAN_STATES = {
    "karnataka", "maharashtra", "telangana", "tamil nadu", "haryana", "delhi", "uttar pradesh",
    "kerala", "west bengal", "gujarat", "rajasthan",
}  # fmt: skip
EXTRA_COUNTRIES = {
    "england": "GB",
    "scotland": "GB",
    "deutschland": "DE",
    "the netherlands": "NL",
    "denmark": "DK",
    "belgium": "BE",
    "austria": "AT",
    "finland": "FI",
    "norway": "NO",
    "czechia": "CZ",
    "czech republic": "CZ",
    "new zealand": "NZ",
    "mexico": "MX",
    "brazil": "BR",
    "united arab emirates": "AE",
    "hong kong": "HK",
}


def detect_work_mode(*texts: str | None) -> WorkModeOrUnknown:
    joined = " ".join(t for t in texts if t).lower()
    if re.search(r"\bhybrid\b", joined):
        return "hybrid"
    if re.search(r"\b(remote|work from home|wfh|anywhere|distributed)\b", joined):
        return "remote"
    if re.search(r"\b(on-?site|in-?office|office-based)\b", joined):
        return "onsite"
    return "unknown"


def _country_code(part: str) -> str | None:
    p = part.strip().lower().rstrip(".")
    if p in COUNTRIES:
        return COUNTRIES[p][1]
    if p in EXTRA_COUNTRIES:
        return EXTRA_COUNTRIES[p]
    return None


def parse_location(raw: str) -> JobLocation:
    """'Bengaluru, Karnataka, India' → Bangalore/IN; 'San Francisco, CA' → US;
    'Remote - EU' → region EU; 'Remote' → no country."""
    text = html.unescape(raw or "").strip()
    low = text.lower()
    low_clean = re.sub(r"\b(remote|hybrid|on-?site|office)\b", " ", low)
    parts = [p.strip() for p in re.split(r"[,/|;\-–()]", low_clean) if p.strip()]
    city: str | None = None
    country: str | None = None
    region: str | None = None
    for p in parts:
        if p in CITIES and city is None:
            city, cc = CITIES[p]
            country = country or cc
            continue
        code = _country_code(p)
        if code:
            country = code
            continue
        if p in US_STATES and city is not None:
            country = "US"
            continue
        if p in INDIAN_STATES:
            country = country or "IN"
            continue
        if p in REGIONS:
            region = REGIONS[p]
    if city is None and parts and country is None and region is None:
        first = parts[0]
        if len(first) > 2 and not _country_code(first):
            city = first.title()
    if country and not region:
        region = country
    if city is None and len(parts) >= 2 and parts[-1] in US_STATES:
        city, country = parts[0].title(), "US"
    if city and len(parts) >= 2 and parts[-1] in US_STATES:
        country = "US"
        region = "US"
    return JobLocation(raw=text, city=city, region=region, country_code=country)


# ---------------------------------------------------------------- salary

_CURRENCY_SYMBOLS = {"₹": "INR", "$": "USD", "€": "EUR", "£": "GBP"}
_CURRENCY_WORDS = {
    "inr": "INR",
    "rs": "INR",
    "rupees": "INR",
    "usd": "USD",
    "eur": "EUR",
    "euro": "EUR",
    "gbp": "GBP",
    "cad": "CAD",
    "sgd": "SGD",
    "aud": "AUD",
}
_NUM = r"(\d+(?:[.,]\d+)*)\s*(k|m|l|lpa|lakhs?|lacs?|cr|crores?)?"


def _to_number(num: str, unit: str | None) -> float:
    n = num.replace(",", "")
    # "45.000" (EU thousands) vs "4.5"
    if re.fullmatch(r"\d{1,3}(\.\d{3})+", n):
        n = n.replace(".", "")
    value = float(n)
    u = (unit or "").lower()
    if u == "k":
        value *= 1_000
    elif u == "m":
        value *= 1_000_000
    elif u in {"l", "lpa", "lakh", "lakhs", "lac", "lacs"}:
        value *= 100_000
    elif u in {"cr", "crore", "crores"}:
        value *= 10_000_000
    return value


def parse_salary(text: str | None, default_currency: str | None = None) -> Money | None:
    """'₹25–35 LPA' → INR 2.5M–3.5M/yr; '$150,000 - $180,000 a year'; '$60/hr'; '€55k'."""
    if not text:
        return None
    t = html.unescape(text).strip()
    low = t.lower()
    currency = None
    for sym, code in _CURRENCY_SYMBOLS.items():
        if sym in t:
            currency = code
            break
    if currency is None:
        for word, code in _CURRENCY_WORDS.items():
            if re.search(rf"\b{word}\b", low):
                currency = code
                break
    if currency is None and re.search(r"\b(lpa|lakhs?|lacs?|crores?)\b", low):
        currency = "INR"
    currency = currency or default_currency
    nums = re.findall(_NUM, low.replace("₹", " ").replace("$", " ").replace("€", " "), re.I)
    values = [_to_number(n, u) for n, u in nums if n and re.search(r"\d", n)]
    values = [v for v in values if v > 0]
    if not values or currency is None:
        return None
    period: SalaryPeriod = "year"
    if re.search(r"(/\s*h(ou)?r|per hour|an hour|hourly)\b", low):
        period = "hour"
    elif re.search(r"(/\s*mo(nth)?|per month|a month|monthly|p\.?m\.?\b)", low):
        period = "month"
    elif re.search(r"(/\s*day|per day|a day|daily)\b", low):
        period = "day"
    lo, hi = values[0], values[1] if len(values) > 1 else None
    # "25-35 LPA": unit only on the second number.
    unit_match = re.findall(_NUM, low, re.I)
    if hi is not None and len(unit_match) > 1 and not unit_match[0][1] and unit_match[1][1]:
        lo = _to_number(unit_match[0][0], unit_match[1][1])
    if hi is not None and hi < lo:
        lo, hi = hi, lo
    return Money(amount_min=lo, amount_max=hi, currency=currency, period=period)


def salary_from_range(
    lo: float | None, hi: float | None, currency: str | None, period: SalaryPeriod = "year"
) -> Money | None:
    if not currency or (not lo and not hi):
        return None
    return Money(amount_min=lo or None, amount_max=hi or None, currency=currency, period=period)


# ---------------------------------------------------------------- hashes


def content_hash(title: str, company: str, description_text: str) -> str:
    """sha256 of normalized title + company + description (whitespace-insensitive)."""
    body = " ".join(description_text.lower().split())
    key = f"{normalize_title(title)}\n{normalize_company(company)}\n{body}"
    return hashlib.sha256(key.encode()).hexdigest()


def fingerprint(company: str, title: str, locations: list[JobLocation]) -> str:
    """Dedupe key: company + normalized title + primary location (city or country)."""
    loc = ""
    if locations:
        first = locations[0]
        loc = (first.city or first.country_code or first.region or "").lower()
    key = f"{normalize_company(company)}|{normalize_title(title)}|{loc}"
    return hashlib.sha256(key.encode()).hexdigest()[:32]


def parse_datetime(value: str | int | float | None) -> datetime | None:
    """ISO strings ('2026-12-10T08:00:00Z'), epoch seconds or milliseconds."""
    if value is None or value == "":
        return None
    if isinstance(value, int | float):
        seconds = value / 1000 if value > 10_000_000_000 else value
        return datetime.fromtimestamp(seconds, tz=UTC)
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def finalize(job: NormalizedJob) -> NormalizedJob:
    """Fill derived fields every connector needs: normalized keys, work mode, hashes."""
    raw_title = job.title
    job.title = clean_title(job.title) or job.title
    job.title_normalized = normalize_title(job.title)
    job.company_normalized = normalize_company(job.company)
    if not job.description_text:
        job.description_text = html_to_text(job.description_html)
    if job.work_mode == "unknown":
        job.work_mode = detect_work_mode(
            raw_title, *(loc.raw for loc in job.locations), job.description_text[:600]
        )
    job.content_hash = content_hash(job.title, job.company, job.description_text)
    job.fingerprint = fingerprint(job.company, job.title, job.locations)
    return job
