-- Phase 3 - Business queries for "Mind the Workplace"
--
-- Notes
--  * "Treatment rate" = % of respondents who have sought treatment (sought_treatment = 1).
--  * Questions about the employer (benefits, anonymity, leave, company size) use the
--    employed_responses view, because self-employed people have no employer to rate.
--  * Small groups are noisy, so grouped queries show the number of respondents (n)
--    and some hide groups below a minimum size (HAVING).
--
-- Each query starts with a line like "-- Q1: title". The Python runner relies on that format.


-- Q1: Headline numbers (business question 1)
SELECT COUNT(*)                                             AS respondents,
       COUNT(DISTINCT year)                                 AS survey_years,
       ROUND(100.0 * AVG(sought_treatment), 1)              AS pct_sought_treatment,
       ROUND(100.0 * SUM(current_condition = 'Yes')
                   / SUM(current_condition <> 'Not asked'), 1) AS pct_reporting_condition,
       ROUND(100.0 * AVG(treatment_gap), 1)                 AS gap_pct_of_those_with_condition
FROM survey_responses;


-- Q2: Treatment rate by employer mental health benefits (business question 2)
SELECT benefits,
       COUNT(*)                                AS n,
       ROUND(100.0 * AVG(sought_treatment), 1) AS pct_sought_treatment
FROM employed_responses
WHERE benefits NOT IN ('Not answered', 'Not applicable', 'Not asked')
GROUP BY benefits
ORDER BY pct_sought_treatment DESC;


-- Q3: Treatment rate by whether anonymity is protected (business question 2)
SELECT anonymity,
       COUNT(*)                                AS n,
       ROUND(100.0 * AVG(sought_treatment), 1) AS pct_sought_treatment
FROM employed_responses
WHERE anonymity NOT IN ('Not answered', 'Not applicable', 'Not asked')
GROUP BY anonymity
ORDER BY pct_sought_treatment DESC;


-- Q4: Treatment rate by how easy it is to take mental health leave (business question 2)
SELECT leave_ease,
       COUNT(*)                                AS n,
       ROUND(100.0 * AVG(sought_treatment), 1) AS pct_sought_treatment
FROM employed_responses
WHERE leave_ease NOT IN ('Not answered', 'Not applicable', 'Not asked')
GROUP BY leave_ease
ORDER BY CASE leave_ease
             WHEN 'Easy'       THEN 1
             WHEN 'Neutral'    THEN 2
             WHEN 'Difficult'  THEN 3
             ELSE 4 END;


-- Q5: Treatment rate by company size (business question 3)
SELECT company_size_group,
       COUNT(*)                                AS n,
       ROUND(100.0 * AVG(sought_treatment), 1) AS pct_sought_treatment
FROM employed_responses
WHERE company_size_group IN ('Small (1-25)', 'Medium (26-500)', 'Large (500+)')
GROUP BY company_size_group
ORDER BY CASE company_size_group
             WHEN 'Small (1-25)'     THEN 1
             WHEN 'Medium (26-500)'  THEN 2
             ELSE 3 END;


-- Q6: Treatment rate by age group (business question 3)
SELECT age_group,
       COUNT(*)                                AS n,
       ROUND(100.0 * AVG(sought_treatment), 1) AS pct_sought_treatment
FROM survey_responses
WHERE age_group <> 'Not answered'
GROUP BY age_group
ORDER BY age_group;


-- Q7: Treatment rate by remote work (business question 3; only asked in 2014 and 2016)
SELECT remote_work,
       COUNT(*)                                AS n,
       ROUND(100.0 * AVG(sought_treatment), 1) AS pct_sought_treatment
FROM employed_responses
WHERE remote_work IN ('Yes', 'Sometimes', 'No')
GROUP BY remote_work
ORDER BY CASE remote_work WHEN 'Yes' THEN 1 WHEN 'Sometimes' THEN 2 ELSE 3 END;


-- Q8: Treatment rate by family history of mental illness
SELECT family_history,
       COUNT(*)                                AS n,
       ROUND(100.0 * AVG(sought_treatment), 1) AS pct_sought_treatment
FROM survey_responses
WHERE family_history NOT IN ('Not answered', 'Not asked')
GROUP BY family_history
ORDER BY pct_sought_treatment DESC;


-- Q9: Who falls into the treatment gap? By gender and age group (business question 4)
-- Only people who say they have a condition are counted; groups under 20 people are hidden.
SELECT gender,
       age_group,
       COUNT(*)                              AS with_condition,
       SUM(treatment_gap)                    AS untreated,
       ROUND(100.0 * AVG(treatment_gap), 1)  AS gap_pct
FROM survey_responses
WHERE treatment_gap IS NOT NULL
  AND gender IN ('Male', 'Female', 'Other / non-binary')
  AND age_group <> 'Not answered'
GROUP BY gender, age_group
HAVING COUNT(*) >= 20
ORDER BY gap_pct DESC;


-- Q10: Treatment rate by survey year, with the change since the previous survey (business question 6)
-- Window function LAG looks at the previous row. There was no 2015 survey, so 2016 is compared with 2014.
WITH yearly AS (
    SELECT year,
           COUNT(*)                                AS respondents,
           ROUND(100.0 * AVG(sought_treatment), 1) AS pct_sought_treatment
    FROM survey_responses
    GROUP BY year
)
SELECT year,
       respondents,
       pct_sought_treatment,
       ROUND(pct_sought_treatment - LAG(pct_sought_treatment) OVER (ORDER BY year), 1)
           AS change_vs_previous_survey
FROM yearly
ORDER BY year;


-- Q11: Countries ranked by treatment rate (only countries with 30+ respondents)
SELECT RANK() OVER (ORDER BY AVG(sought_treatment) DESC) AS rank,
       country,
       COUNT(*)                                          AS respondents,
       ROUND(100.0 * AVG(sought_treatment), 1)           AS pct_sought_treatment
FROM survey_responses
WHERE iso3 IS NOT NULL
GROUP BY country
HAVING COUNT(*) >= 30
ORDER BY rank;


-- Q12: How far is each country from the overall average? (CTE + subquery)
WITH by_country AS (
    SELECT country,
           COUNT(*)              AS respondents,
           AVG(sought_treatment) AS rate
    FROM survey_responses
    WHERE iso3 IS NOT NULL
    GROUP BY country
    HAVING COUNT(*) >= 30
)
SELECT country,
       respondents,
       ROUND(100.0 * rate, 1) AS pct_sought_treatment,
       ROUND(100.0 * (rate - (SELECT AVG(sought_treatment) FROM survey_responses)), 1)
           AS points_vs_overall_average
FROM by_country
ORDER BY points_vs_overall_average DESC;


-- Q13: Country treatment rate next to country context (business question 5)
-- Joins the survey to World Bank (2019) and WHO data. psychiatrists_per_100k is blank for
-- countries WHO did not report, so this query keeps them (LEFT JOIN).
SELECT s.country,
       s.respondents,
       s.pct_sought_treatment,
       c.gdp_per_capita_usd,
       c.health_exp_per_capita_usd,
       c.unemployment_pct,
       c.psychiatrists_per_100k
FROM (
    SELECT iso3,
           country,
           COUNT(*)                                AS respondents,
           ROUND(100.0 * AVG(sought_treatment), 1) AS pct_sought_treatment
    FROM survey_responses
    WHERE iso3 IS NOT NULL
    GROUP BY iso3, country
    HAVING COUNT(*) >= 30
) AS s
LEFT JOIN country_context AS c ON c.iso3 = s.iso3
ORDER BY s.respondents DESC;


-- Q14: Do benefits matter more at small companies? Benefits x company size (supports a recommendation)
-- Combinations with fewer than 30 people are hidden.
SELECT company_size_group,
       benefits,
       COUNT(*)                                AS n,
       ROUND(100.0 * AVG(sought_treatment), 1) AS pct_sought_treatment
FROM employed_responses
WHERE company_size_group IN ('Small (1-25)', 'Medium (26-500)', 'Large (500+)')
  AND benefits IN ('Yes', 'No', 'Don''t know')
GROUP BY company_size_group, benefits
HAVING COUNT(*) >= 30
ORDER BY CASE company_size_group
             WHEN 'Small (1-25)'    THEN 1
             WHEN 'Medium (26-500)' THEN 2
             ELSE 3 END,
         benefits;
