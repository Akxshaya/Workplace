"""Phase 3 - Build the SQLite database for "Mind the Workplace".

Reads:  data/clean/survey_clean.csv               (made in Phase 2)
        data/raw/worldbank_indicators_long.csv    (made in Phase 1)
        data/raw/owid_psychiatrists_per_100k.csv  (made in Phase 1)
Makes:  data/mind_the_workplace.db   (tables are designed in sql/schema.sql)

Install first:  pip3 install pandas
Run (from the 'workplace' folder):  python3 scripts/phase3_build_database.py
"""

import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

# ---------- Settings ----------
SURVEY_FILE = Path("data/clean/survey_clean.csv")
WB_FILE = Path("data/raw/worldbank_indicators_long.csv")
OWID_FILE = Path("data/raw/owid_psychiatrists_per_100k.csv")
SCHEMA_FILE = Path("sql/schema.sql")
DB_FILE = Path("data/mind_the_workplace.db")

MIN_RESPONDENTS = 30  # a country needs this many respondents to count as "big enough"

# The survey spells countries its own way ("Russia", "Czech Republic"), while the World Bank
# and WHO data are joined by 3-letter code. This table links the two. "Other" and
# "Not answered" have no country, so they are not listed (they get a blank code).
COUNTRY_CODES = {
    "Afghanistan": "AFG", "Albania": "ALB", "Algeria": "DZA", "Argentina": "ARG", "Aruba": "ABW",
    "Australia": "AUS", "Austria": "AUT", "Bahamas, The": "BHS", "Bangladesh": "BGD",
    "Belarus": "BLR", "Belgium": "BEL", "Bosnia and Herzegovina": "BIH", "Brazil": "BRA",
    "Brunei": "BRN", "Bulgaria": "BGR", "Cameroon": "CMR", "Canada": "CAN", "Chile": "CHL",
    "China": "CHN", "Colombia": "COL", "Costa Rica": "CRI", "Croatia": "HRV", "Cuba": "CUB",
    "Czech Republic": "CZE", "Denmark": "DNK", "Ecuador": "ECU", "Egypt": "EGY",
    "Estonia": "EST", "Ethiopia": "ETH", "Finland": "FIN", "France": "FRA", "Georgia": "GEO",
    "Germany": "DEU", "Ghana": "GHA", "Greece": "GRC", "Guatemala": "GTM", "Hong Kong": "HKG",
    "Hungary": "HUN", "Iceland": "ISL", "India": "IND", "Indonesia": "IDN", "Iran": "IRN",
    "Ireland": "IRL", "Israel": "ISR", "Italy": "ITA", "Japan": "JPN", "Jordan": "JOR",
    "Kazakhstan": "KAZ", "Kenya": "KEN", "Latvia": "LVA", "Lithuania": "LTU",
    "Macedonia": "MKD", "Malaysia": "MYS", "Mauritius": "MUS", "Mexico": "MEX",
    "Moldova": "MDA", "Mongolia": "MNG", "Netherlands": "NLD", "New Zealand": "NZL",
    "Nigeria": "NGA", "Norway": "NOR", "Pakistan": "PAK", "Panama": "PAN", "Peru": "PER",
    "Philippines": "PHL", "Poland": "POL", "Portugal": "PRT", "Romania": "ROU", "Russia": "RUS",
    "Sao Tome and Principe": "STP", "Saudi Arabia": "SAU", "Serbia": "SRB", "Singapore": "SGP",
    "Slovakia": "SVK", "Slovenia": "SVN", "Somalia": "SOM", "South Africa": "ZAF",
    "Spain": "ESP", "Sri Lanka": "LKA", "Sweden": "SWE", "Switzerland": "CHE", "Taiwan": "TWN",
    "Thailand": "THA", "Turkey": "TUR", "Ukraine": "UKR", "United Kingdom": "GBR",
    "United States of America": "USA", "Uruguay": "URY", "Venezuela": "VEN", "Vietnam": "VNM",
    "Zimbabwe": "ZWE",
}

WB_COLUMNS = ["gdp_per_capita_usd", "unemployment_pct", "health_exp_per_capita_usd"]


# ---------- Step 1: survey + country list ----------
def load_survey():
    df = pd.read_csv(SURVEY_FILE, dtype={"age": "Int64", "sought_treatment": "Int64",
                                         "treatment_gap": "Int64"})
    df["iso3"] = df["country"].map(COUNTRY_CODES)
    no_code = df[df["iso3"].isna()]["country"].value_counts().to_dict()
    print(f"  Survey: {len(df)} rows. No country code for: {no_code}")
    return df


def build_countries(survey):
    countries = survey.dropna(subset=["iso3"])[["iso3", "country"]].drop_duplicates(subset="iso3")
    return countries.rename(columns={"country": "country_name"})


# ---------- Step 2: World Bank (long -> one row per country and year) ----------
def build_indicators(countries):
    wb = pd.read_csv(WB_FILE)
    wb = wb[wb["iso3"].isin(countries["iso3"])]  # drops regions like "World" automatically
    wide = wb.pivot_table(index=["iso3", "year"], columns="indicator", values="value",
                          aggfunc="first").reset_index()
    wide.columns.name = None
    for column in WB_COLUMNS:  # in case an indicator is missing from the download
        if column not in wide:
            wide[column] = np.nan
    return wide[["iso3", "year"] + WB_COLUMNS]


# ---------- Step 3: WHO psychiatrists (via Our World in Data) ----------
def build_workforce(countries):
    owid = pd.read_csv(OWID_FILE)
    # Columns are: country name, 3-letter code, year, value (the value's name is long).
    owid = owid.rename(columns={owid.columns[1]: "iso3", owid.columns[2]: "year",
                                owid.columns[3]: "psychiatrists_per_100k"})
    owid = owid[owid["iso3"].isin(countries["iso3"])]
    owid = owid.sort_values("year").groupby("iso3").tail(1)  # one row per country: its latest year
    return owid[["iso3", "year", "psychiatrists_per_100k"]]


# ---------- Step 4: create the database ----------
def create_database(survey, countries, indicators, workforce):
    DB_FILE.unlink(missing_ok=True)  # start fresh every time
    conn = sqlite3.connect(DB_FILE)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA_FILE.read_text(encoding="utf-8"))

    countries.to_sql("countries", conn, if_exists="append", index=False)  # parent table first
    survey.to_sql("survey_responses", conn, if_exists="append", index=False)
    indicators.to_sql("country_indicators", conn, if_exists="append", index=False)
    workforce.to_sql("mental_health_workforce", conn, if_exists="append", index=False)
    conn.commit()
    return conn


# ---------- Step 5: checks ----------
def run_checks(conn):
    one = lambda sql: conn.execute(sql).fetchone()[0]
    print("\n  Rows in each table:")
    for table in ["countries", "survey_responses", "country_indicators", "mental_health_workforce"]:
        print(f"    {table}: {one(f'SELECT COUNT(*) FROM {table}')}")

    print("  Foreign-key problems:", len(conn.execute("PRAGMA foreign_key_check").fetchall()))

    big = f"""SELECT country FROM survey_responses WHERE iso3 IS NOT NULL
              GROUP BY country HAVING COUNT(*) >= {MIN_RESPONDENTS}"""
    no_wb = [r[0] for r in conn.execute(f"""
        SELECT c.country_name FROM countries c WHERE c.country_name IN ({big})
        AND NOT EXISTS (SELECT 1 FROM country_indicators i WHERE i.iso3 = c.iso3)""")]
    no_who = [r[0] for r in conn.execute(f"""
        SELECT c.country_name FROM countries c WHERE c.country_name IN ({big})
        AND NOT EXISTS (SELECT 1 FROM mental_health_workforce w WHERE w.iso3 = c.iso3)""")]
    n_big = one(f"SELECT COUNT(*) FROM ({big})")
    print(f"\n  Countries with {MIN_RESPONDENTS}+ respondents: {n_big}")
    print(f"    missing World Bank data:      {no_wb or 'none'}")
    print(f"    missing psychiatrist data:    {no_who or 'none'}")


def main():
    for needed in [SURVEY_FILE, WB_FILE, OWID_FILE, SCHEMA_FILE]:
        if not needed.exists():
            raise SystemExit(f"Missing file: {needed}  (run this from the 'workplace' folder)")

    print("=== Preparing the tables ===")
    survey = load_survey()
    countries = build_countries(survey)
    indicators = build_indicators(countries)
    workforce = build_workforce(countries)
    print(f"  {len(countries)} countries, {len(indicators)} indicator rows, "
          f"{len(workforce)} psychiatrist rows")

    print("\n=== Creating the database ===")
    conn = create_database(survey, countries, indicators, workforce)
    run_checks(conn)
    conn.close()
    print(f"\nDone. Database saved to {DB_FILE.resolve()}")


if __name__ == "__main__":
    main()
