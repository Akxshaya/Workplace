"""Phase 2 - Data cleaning for "Mind the Workplace".

Reads the raw survey CSVs (data/raw/survey/<year>/), puts every year into the SAME
set of columns, cleans them, and saves three files in data/clean/:
  survey_clean.csv      the one clean table used in all later phases
  cleaning_log.csv      every decision made, and how many rows it touched
  data_dictionary.csv   what each column means

Install first:  pip install pandas
Run:            python phase2_clean_data.py
"""

import re
from pathlib import Path

import numpy as np
import pandas as pd

# ---------- Settings ----------
RAW_SURVEY_DIR = Path("data/raw/survey")
CLEAN_DIR = Path("data/clean")

# Years we do not use, and why (the reason is written to the cleaning log).
SKIP_YEARS = {2023: "file has only 6 rows, all 'treated'; too small to compare"}

AGE_MIN, AGE_MAX = 18, 75  # ages outside this range are treated as typing errors

# Each clean column -> a phrase that appears in the question text of every year's file.
# We search by phrase (not by column position) because the layout changes each year.
COLUMN_RULES = {
    "age": "your age",
    "gender": "your gender",
    "country": "country do you live",
    "self_employed": "self-employed",
    "company_size": "how many employees",
    "remote_work": "work remotely",
    "benefits": "provide mental health benefits",
    "anonymity": "is your anonymity protected",
    "leave_ease": "medical leave",
    "family_history": "family history",
    "current_condition": "currently have a mental health",
    "treatment": "sought treatment",
}

# ---------- Answer mappings (keys are lower-case) ----------
YES_NO = {"yes": "Yes", "no": "No", "1": "Yes", "0": "No", "1.0": "Yes", "0.0": "No",
          "true": "Yes", "false": "No"}
YES_NO_DONTKNOW = {**YES_NO, "don't know": "Don't know", "i don't know": "Don't know",
                   "not sure": "Don't know"}
BENEFITS = {**YES_NO_DONTKNOW, "not eligible for coverage / n/a": "Not eligible",
            "not eligible for coverage / na": "Not eligible"}
CURRENT_CONDITION = {"yes": "Yes", "no": "No", "maybe": "Maybe", "possibly": "Maybe",
                     "don't know": "Don't know", "i don't know": "Don't know"}
REMOTE = {"yes": "Yes", "always": "Yes", "no": "No", "never": "No", "sometimes": "Sometimes"}
LEAVE = {"very easy": "Easy", "somewhat easy": "Easy", "neither easy nor difficult": "Neutral",
         "somewhat difficult": "Difficult", "difficult": "Difficult", "very difficult": "Difficult",
         "don't know": "Don't know", "i don't know": "Don't know"}
COMPANY_SIZE = {"1-5": "1-5", "6-25": "6-25", "26-100": "26-100", "100-500": "100-500",
                "500-1000": "500-1000", "more than 1000": "More than 1000"}
SIZE_GROUP = {"1-5": "Small (1-25)", "6-25": "Small (1-25)", "26-100": "Medium (26-500)",
              "100-500": "Medium (26-500)", "500-1000": "Large (500+)", "More than 1000": "Large (500+)"}
# Gender answers that are clearly typos or other languages; checked before the general rules.
GENDER_FIXES = {"make": "Male", "mal": "Male", "msle": "Male", "dude": "Male", "cisdude": "Male",
                "masculine": "Male", "masculino": "Male", "varón": "Male", "homem cis": "Male",
                "femile": "Female", "femake": "Female", "femalw": "Female", "femmina": "Female"}
COUNTRY_FIXES = {"united states": "United States of America", "usa": "United States of America",
                 "us": "United States of America", "uk": "United Kingdom"}

TEXT_COLUMNS = ["gender", "country", "self_employed", "company_size", "company_size_group",
                "benefits", "anonymity", "leave_ease", "family_history", "remote_work",
                "current_condition"]
EMPLOYER_COLUMNS = ["company_size", "company_size_group", "benefits", "anonymity", "leave_ease"]

log = []  # the cleaning log; each item is one decision


def note(year, topic, detail):
    log.append({"year": year, "topic": topic, "detail": detail})


# ---------- Helpers ----------
def clean_header(text):
    """Remove HTML tags and asterisks from a column name, then lower-case it."""
    text = re.sub(r"<[^>]+>", "", str(text)).replace("*", "")
    return re.sub(r"\s+", " ", text).strip().lower()


def find_column(df, phrase):
    """Return the first column whose name contains the phrase, or None."""
    for column in df.columns:
        if phrase in column:
            return column
    return None


def tidy(value):
    """Lower-case, trim, and straighten apostrophes so "I don’t know" == "i don't know"."""
    return str(value).replace("’", "'").strip().lower()


def map_answers(series, mapping, year, name):
    """Translate raw answers with a dictionary. Answers we don't recognise become missing (and are logged)."""
    result = series.map(lambda v: mapping.get(tidy(v), np.nan) if pd.notna(v) else np.nan)
    unknown = series.notna() & result.isna()
    if unknown.any():
        examples = series[unknown].astype(str).unique()[:3].tolist()
        note(year, f"{name}: unrecognised answers set to missing", f"{unknown.sum()} rows, e.g. {examples}")
    return result


def clean_age(series, year):
    """Keep ages between AGE_MIN and AGE_MAX. Anything else (-1726, 323, 99999999999...) becomes missing."""
    age = pd.to_numeric(series, errors="coerce")
    invalid = series.notna() & ~age.between(AGE_MIN, AGE_MAX)
    if invalid.any():
        note(year, f"age outside {AGE_MIN}-{AGE_MAX} set to missing",
             f"{invalid.sum()} rows, e.g. {series[invalid].astype(str).unique()[:4].tolist()}")
    age[invalid] = np.nan
    return age.round()


def clean_gender(value):
    """Group the free-text gender answers into Male / Female / Other / Not answered."""
    if pd.isna(value):
        return "Not answered"
    if str(value).strip().lower() in GENDER_FIXES:
        return GENDER_FIXES[str(value).strip().lower()]
    text = re.sub(r"[^a-z ]", " ", str(value).lower()).strip()
    if text == "":
        return "Not answered"
    if re.search(r"trans|non|queer|fluid|agender|enby|androgyn|neutral|other", text):
        return "Other / non-binary"
    if re.search(r"female|woman|femail|\bf\b|\bfem\b", text):
        return "Female"
    if re.search(r"male|\bman\b|\bm\b|mail|malr|\bguy\b", text):
        return "Male"
    return "Other / non-binary"


# ---------- Step 1: standardise one year ----------
def standardize_year(year, raw):
    before = len(raw)
    raw = raw.drop_duplicates()
    if len(raw) < before:
        note(year, "exact duplicate rows removed", f"{before - len(raw)} rows")

    raw.columns = [clean_header(c) for c in raw.columns]
    # The 2014 file uses short headers; give them the longer wording used in later years.
    raw = raw.rename(columns={"age": "what is your age?", "gender": "what is your gender?",
                              "country": "what country do you live in?"})

    # Find each question's column in this year's file.
    found, not_asked = {}, []
    for name, phrase in COLUMN_RULES.items():
        column = find_column(raw, phrase)
        if column is None:
            not_asked.append(name)
            note(year, f"question not in this year's survey: {name}", "column filled with 'Not asked'")
        else:
            found[name] = raw[column]
    nothing = pd.Series(np.nan, index=raw.index)
    get = lambda name: found.get(name, nothing)

    out = pd.DataFrame({"year": year}, index=raw.index)
    out["age"] = clean_age(get("age"), year)
    out["gender"] = get("gender").map(clean_gender)
    out["country"] = get("country").astype("string").str.strip()
    out["country"] = out["country"].str.lower().map(COUNTRY_FIXES).fillna(out["country"])
    out["self_employed"] = map_answers(get("self_employed"), YES_NO, year, "self_employed")
    out["company_size"] = map_answers(get("company_size"), COMPANY_SIZE, year, "company_size")
    out["company_size_group"] = out["company_size"].map(SIZE_GROUP)
    out["benefits"] = map_answers(get("benefits"), BENEFITS, year, "benefits")
    out["anonymity"] = map_answers(get("anonymity"), YES_NO_DONTKNOW, year, "anonymity")
    out["leave_ease"] = map_answers(get("leave_ease"), LEAVE, year, "leave_ease")
    out["family_history"] = map_answers(get("family_history"), YES_NO_DONTKNOW, year, "family_history")
    out["remote_work"] = map_answers(get("remote_work"), REMOTE, year, "remote_work")
    out["current_condition"] = map_answers(get("current_condition"), CURRENT_CONDITION, year, "current_condition")
    treatment = map_answers(get("treatment"), YES_NO, year, "treatment")
    out["sought_treatment"] = treatment.map({"Yes": 1, "No": 0})

    # Missing values: say WHY they are missing.
    out[TEXT_COLUMNS] = out[TEXT_COLUMNS].fillna("Not answered")
    is_self_employed = out["self_employed"] == "Yes"
    for column in EMPLOYER_COLUMNS:  # employer questions are skipped by self-employed people
        out.loc[is_self_employed & (out[column] == "Not answered"), column] = "Not applicable"
    for name in not_asked:  # a question missing from this year's survey (age and treatment stay blank)
        if name in TEXT_COLUMNS:
            out[name] = "Not asked"
    if "company_size" in not_asked:
        out["company_size_group"] = "Not asked"
    return out


# ---------- Step 2: load every year and stack ----------
def load_all_years():
    frames = []
    for year_dir in sorted(RAW_SURVEY_DIR.iterdir()):
        if not (year_dir.is_dir() and year_dir.name.isdigit()):
            continue
        year = int(year_dir.name)
        if year in SKIP_YEARS:
            note(year, "year excluded", SKIP_YEARS[year])
            print(f"  {year}: skipped ({SKIP_YEARS[year]})")
            continue
        files = sorted(year_dir.glob("*.csv"))
        if not files:
            print(f"  {year}: no CSV found, skipped")
            continue
        if len(files) > 1:
            print(f"  {year}: {len(files)} CSVs found, using {files[0].name}")
        raw = pd.read_csv(files[0], encoding="utf-8-sig")
        frames.append(standardize_year(year, raw))
        print(f"  {year}: {len(raw)} raw rows -> {len(frames[-1])} clean rows")
    return pd.concat(frames, ignore_index=True)


# ---------- Step 3: derived columns ----------
def add_derived_columns(df):
    df["age_group"] = pd.cut(df["age"], bins=[17, 24, 34, 44, 54, 75],
                             labels=["18-24", "25-34", "35-44", "45-54", "55+"]).astype("object")
    df["age_group"] = df["age_group"].fillna("Not answered")

    # Treatment gap: among people who SAY they have a condition, did they NOT get treatment?
    has_condition = df["current_condition"] == "Yes"
    df["treatment_gap"] = np.where(has_condition & (df["sought_treatment"] == 0), 1,
                          np.where(has_condition & (df["sought_treatment"] == 1), 0, np.nan))
    note("all", "treatment_gap defined",
         "1 = says 'Yes' to a current condition but no treatment; 0 = condition and treatment; "
         "blank = not 'Yes' or not asked (2014 has no condition question)")

    df.insert(0, "respondent_id", range(1, len(df) + 1))
    for column in ["age", "sought_treatment", "treatment_gap"]:
        df[column] = df[column].astype("Int64")
    return df


# ---------- Step 4: data dictionary ----------
def write_data_dictionary():
    rows = [
        ("respondent_id", "Unique number given to each row by this script"),
        ("year", "Survey year (2014, 2016-2022)"),
        ("age", f"Age in years; blank if outside {AGE_MIN}-{AGE_MAX}"),
        ("age_group", "18-24, 25-34, 35-44, 45-54, 55+"),
        ("gender", "Male, Female, Other / non-binary, or Not answered (grouped from free text)"),
        ("country", "Country the respondent lives in"),
        ("self_employed", "Yes / No"),
        ("company_size", "Number of employees at the respondent's employer"),
        ("company_size_group", "Small (1-25), Medium (26-500), Large (500+)"),
        ("benefits", "Does the employer provide mental health benefits? Yes / No / Don't know / Not eligible"),
        ("anonymity", "Is anonymity protected if you use mental health resources? Yes / No / Don't know"),
        ("leave_ease", "How easy is it to take medical leave for mental health? Easy / Neutral / Difficult / Don't know"),
        ("family_history", "Family history of mental illness? Yes / No / Don't know"),
        ("remote_work", "Works remotely? Only asked in 2014 and 2016 (Yes / Sometimes / No)"),
        ("current_condition", "Currently has a mental health condition? Yes / No / Maybe / Don't know (not asked in 2014)"),
        ("sought_treatment", "1 = has sought treatment, 0 = has not (wording differs slightly by year)"),
        ("treatment_gap", "1 = has a condition but no treatment, 0 = has a condition and treatment, blank = n/a"),
        ("(special values)", "'Not answered' = left blank; 'Not applicable' = self-employed, skipped employer question; 'Not asked' = question not in that year's survey"),
    ]
    pd.DataFrame(rows, columns=["column", "meaning"]).to_csv(CLEAN_DIR / "data_dictionary.csv", index=False)


# ---------- Step 5: quick quality check ----------
def print_checks(df):
    print("\nRows per year:", df["year"].value_counts().sort_index().to_dict())
    print("Treatment rate by year (%):",
          (df.groupby("year")["sought_treatment"].mean() * 100).round(0).to_dict())
    print("Gender:", df["gender"].value_counts().to_dict())
    print("Top countries:", df["country"].value_counts().head(5).to_dict())
    print("Age missing:", int(df["age"].isna().sum()), "| treatment_gap defined for:",
          int(df["treatment_gap"].notna().sum()), "rows")


def main():
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    print("=== Loading and standardising each year ===")
    df = add_derived_columns(load_all_years())
    df.to_csv(CLEAN_DIR / "survey_clean.csv", index=False)
    pd.DataFrame(log).to_csv(CLEAN_DIR / "cleaning_log.csv", index=False)
    write_data_dictionary()
    print_checks(df)
    print(f"\nDone. Saved {len(df)} rows to {(CLEAN_DIR / 'survey_clean.csv').resolve()}")


if __name__ == "__main__":
    main()
