# Mind the Workplace

**What makes employees seek mental health treatment at work, and what gets in the way?**
An end-to-end data analysis of 4,695 survey responses from tech workers (2014–2022), from messy raw files to an interactive dashboard and a set of HR recommendations.

**See it live:** [Interactive dashboard on Tableau Public](YOUR-TABLEAU-LINK) · [Findings report (PDF)](reports/Mind the Workplace - Findings Report.pdf)

![Overview dashboard](dashboard/dashboard3.png)

---

## Why I built this

I wanted a project that looks like real analyst work, not a tidy practice file. Mental health at work is a topic I care about, the data is public, and it is properly messy: the questions change every year, ages come in as −1,726, and one year has 49 different spellings of “male”. Cleaning that up, joining it to outside data, and then asking honest questions of it is the job I’m aiming for.

## The question

A company wants to know why some employees seek mental health treatment and others don’t, which workplace factors help, and what the wider context looks like, so it can design better wellbeing policies. I broke that into six questions:

1. How many employees report a condition, and how many seek treatment?
2. Do employer benefits, anonymity and leave policies make a difference?
3. Does company size, remote work or age matter?
4. Is there a “treatment gap” (a condition but no treatment), and who falls into it?
5. How does treatment-seeking relate to country wealth, health spending and psychiatrist numbers?
6. Has anything changed over the years?

## What I found

- **56.1%** of respondents had sought treatment (95% CI 54.7–57.6%).
- **Benefits matter, and so does knowing about them.** 67.5% of people with employer benefits sought treatment versus 45.9% without. People who weren’t sure whether they had benefits looked just like people who had none (41.9%). The gap is about twenty points at companies of every size.
- **Family history is the strongest link:** 76.8% versus 32.8% (Cramér’s V = 0.41).
- **Younger people and men are least likely to be in treatment.** About 1 in 5 men aged 18–24 who reported a condition had not sought help (13 of 60, a small group worth a closer look, not a conclusion).
- **Treatment rates fell** from about 62% in 2019 to 46% in 2020 and stayed lower, but 2020–2022 have only 131–180 responses a year.
- **Country-level links were suggestive, not proven.** GDP (ρ = 0.57, p = 0.055) and health spending (ρ = 0.50, p = 0.095) across 12 countries just miss significance; psychiatrists per 100,000 showed no link (ρ = 0.07, 9 countries).

The full write-up, with recommendations, is in [`reports/`](reports/).

### Things that surprised me

- I expected benefits to matter most at small companies. They don’t; the effect is about the same everywhere.
- People who rated taking mental health leave as “difficult” had the *highest* treatment rate. I read that as people who have used the system noticing its problems, not as difficult leave helping anyone.
- Anonymity protection was statistically significant but tiny in size. With thousands of rows, a p-value alone would have misled me, so I report effect sizes alongside it.

## How it works

| Step | What I did | Tools |
|---|---|---|
| 1. Collect | Scraped the survey publisher’s page for each year’s data link, pulled GDP and health spending from the World Bank API, downloaded WHO psychiatrist data. Raw files are never edited, and a manifest records where each came from. | Python (requests, BeautifulSoup, pandas) |
| 2. Clean | Matched questions across 8 survey years by their wording (not column position), grouped free-text gender answers, blanked impossible ages, labelled every missing value by *why* it’s missing, and logged every decision. | Python (pandas), Excel (inspection) |
| 3. Store and query | Designed a small relational database (4 tables, 2 views) and wrote 14 queries with joins, CTEs, window functions and subqueries. | SQL (SQLite) |
| 4. Analyse | Treatment rates with 95% confidence intervals, chi-square tests with Cramér’s V, Spearman correlations across countries, four charts. | Python (SciPy, Matplotlib) |
| 5. Cross-check | Rebuilt the key numbers with pivot tables and formulas and reconciled them to the SQL results. | Excel |
| 6. Present | Three-page interactive dashboard: overview, workplace factors, global context. | Tableau Public |
| 7. Report | Findings, recommendations and limitations written for an HR audience. | — |

**What's in this repo?**

mind-the-workplace/
├── data/
│   ├── raw/              downloaded files, never edited (manifest.csv lists sources)
│   ├── clean/            survey_clean.csv, cleaning_log.csv, data_dictionary.csv
│   ├── sql_results/      output of each SQL query (Q1–Q14)
│   ├── descriptive_rates.csv
│   ├── statistical_tests.csv
│   └── mind_the_workplace.db
├── scripts/              Python scripts, one per phase
├── sql/                  schema.sql and queries.sql
├── excel/                workbook, pivot tables, formula checks, screenshots
├── dashboard/            Tableau workbook and screenshots
└── reports/              findings report and charts

## Run it yourself

Python 3.9+ is enough. From the project folder:

```
pip install -r requirements.txt
python scripts/phase1_collect_data.py      # downloads and scrapes; lists any survey CSVs to fetch by hand
python scripts/phase2_clean_data.py        # builds data/clean/survey_clean.csv
python scripts/phase3_build_database.py    # builds the SQLite database
python scripts/phase3_run_queries.py       # runs the 14 queries
python scripts/phase4_analysis.py          # charts and statistical tests
```

The survey files come from Kaggle and need a free account, so the first script tells you which ones to download by hand and where to put them (`data/raw/survey/<year>/`).

## Honest limitations

- The respondents are self-selected tech workers, 59% from the US, and everything is self-reported. The results don’t describe all workers.
- These are associations, not causes.
- The treatment question was reworded between 2014 and later years.
- Some groups are small: non-binary respondents (110), men aged 18–24 with a condition (60), and the single years 2020–2022.
- Only 12 countries have 30 or more respondents, and psychiatrist data covers 9 of them (none for the US, India or Sweden).
- A few judgement calls (gender grouping, the 18–75 age rule, leaving out the 2023 file with 6 rows) are documented in `data/clean/cleaning_log.csv`.

## Ethics

This is aggregate analysis of anonymous, public survey data. It is not medical advice and not a diagnosis tool. Mental health is a sensitive topic, so I’ve kept the framing analytical and respectful.

## Data sources and credits

- **OSMI Mental Health in Tech Surveys** (2014, 2016–2022): © Open Sourcing Mental Health, shared under CC BY-SA.
- **World Bank:** GDP per capita, health expenditure per capita, unemployment (CC BY 4.0).
- **WHO** psychiatrists per 100,000 people, via Our World in Data (CC BY).

## About me

I’m Akshaya, a data analyst building a portfolio through self-directed projects. This one is my end-to-end showcase: collection, cleaning, SQL, statistics, Excel and dashboards.

[LinkedIn](linkedin.com/in/akshaya-sivanandhini) · [Email](akshayasivanandhini@gmail.com)
