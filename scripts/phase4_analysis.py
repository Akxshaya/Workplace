"""Phase 4 - Analysis and statistics for "Mind the Workplace".

Reads the SQLite database from Phase 3 and answers the six business questions with
simple statistics and charts. Nothing pops up on screen; everything is saved.

Makes:  reports/figures/*.png        the charts
        data/descriptive_rates.csv   every treatment rate with its 95% confidence interval
        data/statistical_tests.csv   chi-square and Spearman results

Install first:  pip3 install pandas scipy matplotlib
Run (from the 'workplace' folder):  python3 scripts/phase4_analysis.py
"""

import sqlite3
from math import sqrt
from pathlib import Path

import matplotlib
matplotlib.use("Agg")  # save charts to files instead of opening windows
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter, NullFormatter
import pandas as pd
from scipy.stats import chi2_contingency, spearmanr

# ---------- Settings ----------
DB_FILE = Path("data/mind_the_workplace.db")
FIG_DIR = Path("reports/figures")
RATES_FILE = Path("data/descriptive_rates.csv")
TESTS_FILE = Path("data/statistical_tests.csv")

MIN_RESPONDENTS = 30   # a country needs this many respondents to be included (same as Phase 3)
COLOR = "#4C72B0"
ANSWERS = ["Yes", "No", "Don't know"]

# Workplace and personal factors compared in the charts: (title, column, answers in display order, who is included)
# "employed" = people who are not self-employed (they are the only ones with an employer to rate).
FACTORS = [
    ("Employer mental health benefits", "benefits", ANSWERS, "employed"),
    ("Anonymity protected", "anonymity", ANSWERS, "employed"),
    ("Ease of taking leave", "leave_ease", ["Easy", "Neutral", "Difficult", "Don't know"], "employed"),
    ("Company size", "company_size_group", ["Small (1-25)", "Medium (26-500)", "Large (500+)"], "employed"),
    ("Remote work (2014 and 2016 only)", "remote_work", ["Yes", "Sometimes", "No"], "employed"),
    ("Family history of mental illness", "family_history", ANSWERS, "all"),
    ("Age group", "age_group", ["18-24", "25-34", "35-44", "45-54", "55+"], "all"),
]

# The three factors we test with chi-square (the ones tied to business questions 2 and 4)
CHI_SQUARE_TESTS = [
    ("Employer mental health benefits", "benefits", "employed"),
    ("Anonymity protected", "anonymity", "employed"),
    ("Family history of mental illness", "family_history", "all"),
]


# ---------- Helpers ----------
def proportion_ci(successes, n, z=1.96):
    """95% confidence interval for a share (Wilson method, works for small groups too). Returns (low, high) in %."""
    p = successes / n
    centre = (p + z**2 / (2 * n)) / (1 + z**2 / n)
    half = z * sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / (1 + z**2 / n)
    return 100 * (centre - half), 100 * (centre + half)


def rate_table(df, column, levels, factor, outcome="sought_treatment"):
    """For each answer in `levels`: how many people, what % had the outcome, and its 95% confidence interval."""
    data = df.dropna(subset=[outcome])
    rows = []
    for level in levels:
        group = data[data[column] == level]
        if len(group) == 0:
            continue
        low, high = proportion_ci(int(group[outcome].sum()), len(group))
        rows.append({"factor": factor, "level": level, "n": len(group),
                     "rate_pct": 100 * group[outcome].mean(), "ci_low": low, "ci_high": high})
    return pd.DataFrame(rows)


def p_text(p):
    return "<0.001" if p < 0.001 else f"{p:.3f}"


def effect_label(v):
    """Plain-English size of Cramer's V (for a 2-column table)."""
    if v < 0.1:
        return "negligible"
    if v < 0.3:
        return "small"
    if v < 0.5:
        return "medium"
    return "large"


def chi_square(df, column, factor):
    """Is the factor linked to treatment-seeking? Returns one results row (p-value + Cramer's V)."""
    data = df[df[column].isin(ANSWERS)].dropna(subset=["sought_treatment"])
    table = pd.crosstab(data[column], data["sought_treatment"])
    chi2, p, _, _ = chi2_contingency(table)
    n = int(table.values.sum())
    v = sqrt(chi2 / (n * (min(table.shape) - 1)))  # Cramer's V: how big the link is (0 = none, 1 = perfect)
    return {"test": "Chi-square", "variable": factor, "n": n, "statistic": round(chi2, 1),
            "p_value": p, "effect_size": round(v, 3), "reading": f"{effect_label(v)} effect (Cramer's V)"}


def strength_label(rho, p):
    size = "weak" if abs(rho) < 0.3 else "moderate" if abs(rho) < 0.6 else "strong"
    return f"{size} {'positive' if rho > 0 else 'negative'}" + ("" if p < 0.05 else ", not significant")


def spearman(data, column, label):
    """Do countries with higher `column` have higher treatment rates? (rank correlation, one row of results)"""
    sub = data.dropna(subset=[column])
    rho, p = spearmanr(sub[column], sub["rate_pct"])
    return {"test": "Spearman", "variable": f"treatment rate vs {label}", "n": len(sub),
            "statistic": round(rho, 2), "p_value": p, "effect_size": round(rho, 2),
            "reading": strength_label(rho, p)}


# ---------- Step 1: load the data from the database ----------
def load_data():
    conn = sqlite3.connect(DB_FILE)
    survey = pd.read_sql_query("SELECT * FROM survey_responses", conn)
    employed = pd.read_sql_query("SELECT * FROM employed_responses", conn)
    context = pd.read_sql_query("SELECT * FROM country_context", conn)
    conn.close()
    return survey, employed, context


# ---------- Step 2: treatment rates + confidence intervals ----------
def descriptive_rates(survey, employed):
    everyone = survey.assign(all_respondents="All respondents")
    tables = [rate_table(everyone, "all_respondents", ["All respondents"], "Overall")]
    for title, column, levels, who in FACTORS:
        tables.append(rate_table(employed if who == "employed" else survey, column, levels, title))
    years = sorted(survey["year"].unique())
    tables.append(rate_table(survey, "year", years, "Survey year"))
    with_condition = survey.dropna(subset=["treatment_gap"])
    tables.append(rate_table(with_condition.assign(all_respondents="All"), "all_respondents", ["All"],
                             "Treatment gap overall", outcome="treatment_gap"))
    tables.append(rate_table(with_condition, "gender", ["Male", "Female", "Other / non-binary"],
                             "Treatment gap by gender", outcome="treatment_gap"))
    tables.append(rate_table(with_condition, "age_group", ["18-24", "25-34", "35-44", "45-54", "55+"],
                             "Treatment gap by age group", outcome="treatment_gap"))
    result = pd.concat(tables, ignore_index=True)
    result.round(1).to_csv(RATES_FILE, index=False)
    return result


# ---------- Step 3: charts ----------
def bar_panel(ax, table, title, overall):
    x = list(range(len(table)))
    err = [(table["rate_pct"] - table["ci_low"]).values, (table["ci_high"] - table["rate_pct"]).values]
    ax.bar(x, table["rate_pct"], yerr=err, capsize=4, color=COLOR, width=0.65)
    ax.axhline(overall, color="grey", linestyle="--", linewidth=1)
    ax.set_xticks(x)
    ax.set_xticklabels([f"{level}\nn={n}" for level, n in zip(table["level"], table["n"])], fontsize=8)
    ax.set_ylim(0, 100)
    ax.set_title(title, fontsize=10)


def chart_factors(rates):
    overall = rates.loc[rates["factor"] == "Overall", "rate_pct"].iloc[0]
    fig, axes = plt.subplots(2, 4, figsize=(18, 8))
    axes = axes.flatten()
    for ax, (title, *_ ) in zip(axes, FACTORS):
        bar_panel(ax, rates[rates["factor"] == title], title, overall)
    axes[len(FACTORS)].axis("off")  # 7 charts, 8 slots
    axes[len(FACTORS)].text(0.05, 0.5, "Bars: % who sought treatment\nBlack lines: 95% confidence interval\n"
                            f"Dashed line: overall rate ({overall:.1f}%)", fontsize=10, va="center")
    for ax in axes[[0, 4]]:
        ax.set_ylabel("% who sought treatment")
    fig.suptitle("Who seeks mental health treatment? Rates by workplace and personal factors", fontsize=13)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "1_treatment_by_factor.png", dpi=150)
    plt.close(fig)


def chart_trend(rates):
    table = rates[rates["factor"] == "Survey year"]
    fig, ax = plt.subplots(figsize=(9, 5))
    x = list(range(len(table)))
    err = [(table["rate_pct"] - table["ci_low"]).values, (table["ci_high"] - table["rate_pct"]).values]
    ax.errorbar(x, table["rate_pct"], yerr=err, marker="o", capsize=4, color=COLOR)
    ax.set_xticks(x)
    ax.set_xticklabels([f"{int(y)}\nn={n}" for y, n in zip(table["level"], table["n"])], fontsize=9)
    ax.set_ylim(30, 80)
    ax.set_ylabel("% who sought treatment")
    ax.set_title("Treatment rate by survey year (95% confidence intervals)\nThere was no 2015 survey")
    fig.tight_layout()
    fig.savefig(FIG_DIR / "2_trend_by_year.png", dpi=150)
    plt.close(fig)


def chart_gap(rates):
    gap = rates.loc[rates["factor"] == "Treatment gap overall", "rate_pct"].iloc[0]
    fig, axes = plt.subplots(1, 2, figsize=(11, 5))
    for ax, title in zip(axes, ["Treatment gap by gender", "Treatment gap by age group"]):
        bar_panel(ax, rates[rates["factor"] == title], title, gap)
        ax.set_ylim(0, 30)
    axes[0].set_ylabel("% with a condition who did NOT seek treatment")
    fig.suptitle(f"Treatment gap among people who report a condition (2016-2022). Dashed line = overall gap ({gap:.1f}%)", fontsize=11)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "3_treatment_gap.png", dpi=150)
    plt.close(fig)


def chart_countries(country):
    columns = [("health_exp_per_capita_usd", "Health spending per person, 2019 (US$, log scale)", True),
               ("gdp_per_capita_usd", "GDP per person, 2019 (US$, log scale)", True),
               ("psychiatrists_per_100k", "Psychiatrists per 100,000 people (WHO)", False)]
    fig, axes = plt.subplots(1, 3, figsize=(18, 5.5))
    for ax, (column, label, log) in zip(axes, columns):
        sub = country.dropna(subset=[column])
        rho, p = spearmanr(sub[column], sub["rate_pct"])
        ax.scatter(sub[column], sub["rate_pct"], s=sub["respondents"] / 8 + 25, color=COLOR, alpha=0.7)
        for _, row in sub.iterrows():
            ax.annotate(row["iso3"], (row[column], row["rate_pct"]), fontsize=8, xytext=(5, 4), textcoords="offset points")
        if log:
            ax.set_xscale("log")
            ax.xaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value:,.0f}"))
            ax.xaxis.set_minor_formatter(NullFormatter())  # hide the crowded in-between labels
        ax.set_xlabel(label)
        ax.set_title(f"Spearman rho = {rho:.2f}, p = {p:.2f}  ({len(sub)} countries)", fontsize=10)
    axes[0].set_ylabel("% who sought treatment")
    fig.suptitle(f"Country level: treatment rate vs country context (countries with {MIN_RESPONDENTS}+ respondents; bubble size = respondents)", fontsize=11)
    fig.tight_layout()
    fig.savefig(FIG_DIR / "4_country_context.png", dpi=150)
    plt.close(fig)


# ---------- Step 4: statistical tests ----------
def run_tests(survey, employed, country):
    rows = []
    for factor, column, who in CHI_SQUARE_TESTS:
        rows.append(chi_square(employed if who == "employed" else survey, column, factor))
    rows.append(spearman(country, "health_exp_per_capita_usd", "health spending per person"))
    rows.append(spearman(country, "gdp_per_capita_usd", "GDP per person"))
    rows.append(spearman(country, "psychiatrists_per_100k", "psychiatrists per 100k"))
    tests = pd.DataFrame(rows)
    out = tests.copy()
    out["p_value"] = out["p_value"].map(p_text)
    out.to_csv(TESTS_FILE, index=False)
    return tests


def country_table(survey, context):
    by_country = (survey.dropna(subset=["iso3", "sought_treatment"]).groupby("iso3")
                  .agg(respondents=("sought_treatment", "size"), rate_pct=("sought_treatment", "mean"))
                  .reset_index())
    by_country["rate_pct"] *= 100
    by_country = by_country[by_country["respondents"] >= MIN_RESPONDENTS]
    return by_country.merge(context, on="iso3", how="left")


# ---------- Step 5: print the findings ----------
def print_findings(rates, tests):
    o = rates[rates["factor"] == "Overall"].iloc[0]
    print(f"\nOverall: {o['rate_pct']:.1f}% sought treatment (95% CI {o['ci_low']:.1f} to {o['ci_high']:.1f}, n = {int(o['n'])})")

    print("\nChi-square tests (is the factor linked to seeking treatment?)")
    for t in tests[tests["test"] == "Chi-square"].itertuples():
        print(f"  {t.variable}: chi2 = {t.statistic}, p {p_text(t.p_value)}, Cramer's V = {t.effect_size} -> {t.reading}")

    print("\nSpearman correlations across countries (treatment rate vs country context)")
    for t in tests[tests["test"] == "Spearman"].itertuples():
        print(f"  {t.variable}: rho = {t.statistic}, p = {p_text(t.p_value)}, {t.n} countries -> {t.reading}")

    print("\nYearly rates:", {int(r.level): round(r.rate_pct, 1) for r in rates[rates['factor'] == 'Survey year'].itertuples()})


def main():
    if not DB_FILE.exists():
        raise SystemExit(f"Missing file: {DB_FILE}  (run phase3_build_database.py first, from the 'workplace' folder)")
    FIG_DIR.mkdir(parents=True, exist_ok=True)

    survey, employed, context = load_data()
    print(f"Loaded {len(survey)} respondents ({len(employed)} not self-employed)")

    rates = descriptive_rates(survey, employed)
    country = country_table(survey, context)
    tests = run_tests(survey, employed, country)

    chart_factors(rates)
    chart_trend(rates)
    chart_gap(rates)
    chart_countries(country)

    print_findings(rates, tests)
    print(f"\nDone. Charts in {FIG_DIR.resolve()}\n      Tables: {RATES_FILE.resolve()}, {TESTS_FILE.resolve()}")


if __name__ == "__main__":
    main()
