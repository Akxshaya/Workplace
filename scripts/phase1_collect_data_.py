"""Phase 1 - Data collection for "Mind the Workplace".

Collects four things and saves them, untouched, into data/raw/:
  1. Psychiatrists per 100,000 people (WHO data via Our World in Data, CSV download)
  2. Links to the OSMH survey data, SCRAPED from the OSMH research page (requests + BeautifulSoup)
  3. World Bank indicators (API)
  4. A status check: which survey years have their CSV saved, and which still need a manual download

Install first:  pip install requests beautifulsoup4 pandas
Run:            python phase1_collect_data_v6.py
"""

import json
import re
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin

import pandas as pd
import requests
from bs4 import BeautifulSoup

# ---------- Settings ----------
RAW_DIR = Path("data/raw")
SURVEY_DIR = RAW_DIR / "survey"
SOURCES_FILE = RAW_DIR / "survey_sources.csv"

HEADERS = {
    "User-Agent": "MindTheWorkplace/1.0 (student portfolio project; you@example.com)"
}

OWID_URL = "https://ourworldindata.org/grapher/psychiatrists-working-in-the-mental-health-sector.csv?csvType=full"

# Copy this from your browser's address bar while you are on the research page
# (the page that shows "Get raw data" buttons for 2023, 2022, 2021 ...).
OSMI_RESEARCH_URL = "https://osmhhelp.org/research.html"

WB_URL = "https://api.worldbank.org/v2/country/all/indicator/{code}"
WB_INDICATORS = {
    "NY.GDP.PCAP.CD": "gdp_per_capita_usd",
    "SL.UEM.TOTL.ZS": "unemployment_pct",
    "SH.XPD.CHEX.PC.CD": "health_exp_per_capita_usd",
}
WB_DATE_RANGE = "2014:2023"

YEAR_PATTERN = re.compile(r"20\d\d")
HEADING_TAGS = ["h1", "h2", "h3", "h4"]


# ---------- Helpers ----------
def make_folders():
    SURVEY_DIR.mkdir(parents=True, exist_ok=True)


def fetch(url, params=None, tries=3):
    """Download a URL. Retry a few times if the internet hiccups."""
    for attempt in range(1, tries + 1):
        try:
            response = requests.get(url, params=params, headers=HEADERS, timeout=30)
            response.raise_for_status()
            return response
        except requests.RequestException as error:
            print(f"  Attempt {attempt}/{tries} failed: {error}")
            if attempt == tries:
                raise
            time.sleep(2 * attempt)


# ---------- Step 1: Mental health workforce (WHO data via Our World in Data) ----------
def download_mental_health_workers():
    response = fetch(OWID_URL)
    out_file = RAW_DIR / "owid_psychiatrists_per_100k.csv"
    out_file.write_bytes(response.content)  # save exactly what we received
    df = pd.read_csv(out_file)  # peek only; the saved file is not changed
    print(f"  Saved {len(df)} rows, columns: {list(df.columns)}")


# ---------- Step 2: Web scraping - find the survey data links ----------
def is_year_heading(tag):
    """True for a heading tag whose whole text is a year, like <h2>2023</h2>."""
    return tag.name in HEADING_TAGS and YEAR_PATTERN.fullmatch(tag.get_text(strip=True)) is not None


def scrape_osmi_links():
    response = fetch(OSMI_RESEARCH_URL)
    (RAW_DIR / "osmi_research_page.html").write_text(response.text, encoding="utf-8")

    soup = BeautifulSoup(response.text, "html.parser")
    rows = []

    for heading in soup.find_all(is_year_heading):
        year = int(heading.get_text(strip=True))

        # Walk forward from this year's heading until we hit the next year's heading.
        for element in heading.find_all_next():
            if is_year_heading(element):
                break
            if element.name == "a" and "raw data" in element.get_text(strip=True).lower():
                href = element.get("href", "")
                if not href or href.startswith("#"):
                    print(f"  {year}: 'raw data' button has no real link (href={href!r})")
                    break
                rows.append({"year": year, "link": urljoin(OSMI_RESEARCH_URL, href)})
                break

    if not rows:
        raise RuntimeError("Found no 'Get raw data' links. Check OSMI_RESEARCH_URL and the page layout.")

    pd.DataFrame(rows).to_csv(SOURCES_FILE, index=False)
    print(f"  Found links for {len(rows)} survey years: {[r['year'] for r in rows]}")


# ---------- Step 3: World Bank ----------
def download_world_bank():
    all_rows = []
    for code, nice_name in WB_INDICATORS.items():
        print(f"  Indicator {code} ({nice_name})")
        raw_pages = []
        page = 1
        while True:
            params = {"format": "json", "per_page": 1000, "date": WB_DATE_RANGE, "page": page}
            payload = fetch(WB_URL.format(code=code), params=params).json()

            if len(payload) < 2 or payload[1] is None:
                raise RuntimeError(f"No data for {code}. API said: {payload[0]}")

            meta, records = payload
            raw_pages.append(payload)
            for record in records:
                all_rows.append(
                    {
                        "country": record["country"]["value"],
                        "iso3": record["countryiso3code"],
                        "year": int(record["date"]),
                        "indicator": nice_name,
                        "value": record["value"],
                    }
                )
            if page >= meta["pages"]:
                break
            page += 1

        (RAW_DIR / f"worldbank_{code}.json").write_text(
            json.dumps(raw_pages, indent=2), encoding="utf-8"
        )

    pd.DataFrame(all_rows).to_csv(RAW_DIR / "worldbank_indicators_long.csv", index=False)
    print(f"  Saved {len(all_rows)} World Bank rows")


# ---------- Step 4: Survey files - which years do we have? ----------
def check_surveys():
    sources = pd.read_csv(SOURCES_FILE)

    rows = []
    for row in sources.itertuples():
        year_dir = SURVEY_DIR / str(row.year)
        year_dir.mkdir(exist_ok=True)
        rows.append({"year": row.year, "link": row.link, "csv_saved": any(year_dir.glob("*.csv"))})

    df = pd.DataFrame(rows)
    df.to_csv(RAW_DIR / "survey_status.csv", index=False)

    have = df[df["csv_saved"]]
    missing = df[~df["csv_saved"]]
    print(f"  CSV found for: {list(have['year'])}")
    if missing.empty:
        print("  All survey years are in place.")
        return
    print("  STILL MISSING (download by hand from Kaggle):")
    for row in missing.itertuples():
        print(f"    {row.year}: {row.link}")
         print(f"          save the CSV in {SURVEY_DIR / str(row.year)}/")


# ---------- Step 5: Receipt ----------
def find_source(relative_path, survey_links):
    """Work out where a raw file came from."""
    name = relative_path.name
    parts = relative_path.parts

    if name == "owid_psychiatrists_per_100k.csv":
        return OWID_URL
    if name == "osmi_research_page.html":
        return OSMI_RESEARCH_URL
    if name.startswith("worldbank_") and name.endswith(".json"):
        code = name[len("worldbank_"):-len(".json")]
        return WB_URL.format(code=code)
    if parts[0] == "survey" and len(parts) > 2:
        return survey_links.get(parts[1], "")  # parts[1] is the year folder
    return "created by this script"


def write_manifest():
    # Map each survey year to the link we scraped for it
    survey_links = {}
    if SOURCES_FILE.exists():
        survey_links = {str(r.year): r.link for r in pd.read_csv(SOURCES_FILE).itertuples()}

    rows = []
    for path in sorted(RAW_DIR.rglob("*")):
        if path.is_file() and path.name != "manifest.csv":
            relative = path.relative_to(RAW_DIR)
            rows.append(
                {
                    "file": str(relative),
                    "source_url": find_source(relative, survey_links),
                    "size_kb": round(path.stat().st_size / 1024, 1),
                    "saved_at": datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d %H:%M"),
                }
            )
    pd.DataFrame(rows).to_csv(RAW_DIR / "manifest.csv", index=False)
    print(f"  manifest.csv lists {len(rows)} files")


def run_step(title, function):
    """Run one step. If it breaks, print why and keep going."""
    print(f"\n=== {title} ===")
    try:
        function()
    except Exception as error:
        print(f"  STEP FAILED: {error}")


def main():
    make_folders()
    run_step("1. Psychiatrists per 100,000 (WHO via OWID)", download_mental_health_workers)
    run_step("2. Scraping OSMH survey links", scrape_osmi_links)
    run_step("3. World Bank indicators", download_world_bank)
    run_step("4. Survey files check", check_surveys)
    run_step("5. Writing manifest", write_manifest)
    print("\nDone. Raw files are in", RAW_DIR.resolve())


if __name__ == "__main__":
    main()
