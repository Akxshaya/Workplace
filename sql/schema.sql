-- Phase 3 - Database design for "Mind the Workplace"
--
--   countries ----< survey_responses      (one country has many respondents)
--   countries ----< country_indicators    (one row per country per year: World Bank)
--   countries ---- mental_health_workforce (one row per country: WHO via OWID)
--
-- Two views keep the later queries short:
--   employed_responses  survey rows for people who are NOT self-employed
--   country_context     one row per country with its 2019 indicators + psychiatrist count

CREATE TABLE countries (
    iso3          TEXT PRIMARY KEY,          -- 3-letter code, e.g. USA
    country_name  TEXT NOT NULL              -- name as written in the survey
);

CREATE TABLE survey_responses (
    respondent_id       INTEGER PRIMARY KEY,
    year                INTEGER NOT NULL,
    age                 INTEGER,
    age_group           TEXT,
    gender              TEXT,
    country             TEXT,
    iso3                TEXT REFERENCES countries(iso3),   -- NULL if the country is unknown
    self_employed       TEXT,
    company_size        TEXT,
    company_size_group  TEXT,
    benefits            TEXT,
    anonymity           TEXT,
    leave_ease          TEXT,
    family_history      TEXT,
    remote_work         TEXT,
    current_condition   TEXT,
    sought_treatment    INTEGER,                 -- 1 = yes, 0 = no
    treatment_gap       INTEGER                  -- 1 = condition but no treatment, 0 = condition and treatment, NULL = n/a
);

CREATE TABLE country_indicators (
    iso3                       TEXT    NOT NULL REFERENCES countries(iso3),
    year                       INTEGER NOT NULL,
    gdp_per_capita_usd         REAL,
    unemployment_pct           REAL,
    health_exp_per_capita_usd  REAL,
    PRIMARY KEY (iso3, year)
);

CREATE TABLE mental_health_workforce (
    iso3                    TEXT PRIMARY KEY REFERENCES countries(iso3),
    year                    INTEGER NOT NULL,    -- the year WHO reported this number (differs by country)
    psychiatrists_per_100k  REAL
);

CREATE VIEW employed_responses AS
SELECT * FROM survey_responses
WHERE self_employed = 'No';

CREATE VIEW country_context AS
SELECT c.iso3,
       c.country_name,
       i.gdp_per_capita_usd,
       i.unemployment_pct,
       i.health_exp_per_capita_usd,
       w.psychiatrists_per_100k
FROM countries c
LEFT JOIN country_indicators i      ON i.iso3 = c.iso3 AND i.year = 2019
LEFT JOIN mental_health_workforce w ON w.iso3 = c.iso3;
