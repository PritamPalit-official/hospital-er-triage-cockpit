-- DuckDB SQL Pipeline: Standardize Clinical Shifts, Acuity SLAs, and ER Bottleneck Views

CREATE OR REPLACE TABLE fact_er_encounters AS
SELECT
    visit_id,
    patient_id,
    CAST(arrival_ts AS TIMESTAMP) AS arrival_ts,
    CAST(arrival_ts AS DATE) AS arrival_date,
    STRFTIME(CAST(arrival_ts AS TIMESTAMP), '%Y-%m') AS arrival_month,
    STRFTIME(CAST(arrival_ts AS TIMESTAMP), '%a') AS arrival_day_of_week,
    EXTRACT(ISODOW FROM CAST(arrival_ts AS TIMESTAMP)) AS arrival_day_num,
    EXTRACT(HOUR FROM CAST(arrival_ts AS TIMESTAMP)) AS arrival_hour,
    CASE
        WHEN EXTRACT(HOUR FROM CAST(arrival_ts AS TIMESTAMP)) BETWEEN 7 AND 14 THEN 'Morning 07-15'
        WHEN EXTRACT(HOUR FROM CAST(arrival_ts AS TIMESTAMP)) BETWEEN 15 AND 22 THEN 'Evening 15-23'
        ELSE 'Night 23-07'
    END AS shift_name,
    department,
    triage_acuity,
    age_group,
    ROUND(CAST(wait_time_mins AS DOUBLE), 1) AS wait_time_mins,
    CASE triage_acuity
        WHEN 'Critical' THEN 15
        WHEN 'Urgent' THEN 30
        WHEN 'Semi-Urgent' THEN 60
        ELSE 120
    END AS target_sla_mins,
    CASE
        WHEN wait_time_mins > (
            CASE triage_acuity
                WHEN 'Critical' THEN 15
                WHEN 'Urgent' THEN 30
                WHEN 'Semi-Urgent' THEN 60
                ELSE 120
            END
        ) THEN 1 ELSE 0
    END AS sla_breach_flag,
    ROUND(CAST(bed_turnover_mins AS DOUBLE), 1) AS bed_turnover_mins,
    ROUND(CAST(patient_satisfaction_score AS DOUBLE), 2) AS patient_satisfaction_score,
    CAST(admitted_flag AS INTEGER) AS admitted_flag
FROM raw_er_encounters
WHERE visit_id IS NOT NULL;


-- View 1: Executive Monthly Triage & Admission KPIs
CREATE OR REPLACE VIEW v_executive_triage_kpis AS
SELECT
    arrival_month,
    COUNT(*) AS encounters,
    ROUND(MEDIAN(wait_time_mins), 1) AS median_wait_mins,
    ROUND(AVG(wait_time_mins), 1) AS avg_wait_mins,
    ROUND(AVG(sla_breach_flag) * 100.0, 2) AS sla_breach_pct,
    ROUND(AVG(admitted_flag) * 100.0, 2) AS admission_rate_pct,
    ROUND(AVG(bed_turnover_mins), 1) AS avg_bed_turnover_mins,
    ROUND(AVG(patient_satisfaction_score), 2) AS avg_satisfaction_score
FROM fact_er_encounters
GROUP BY arrival_month
ORDER BY arrival_month;


-- View 2: Day of Week x Arrival Hour Bottleneck Heatmap
CREATE OR REPLACE VIEW v_day_hour_bottleneck_heatmap AS
SELECT
    arrival_day_num,
    arrival_day_of_week,
    arrival_hour,
    shift_name,
    COUNT(*) AS encounters,
    ROUND(MEDIAN(wait_time_mins), 1) AS median_wait_mins,
    ROUND(AVG(wait_time_mins), 1) AS avg_wait_mins,
    ROUND(AVG(sla_breach_flag) * 100.0, 2) AS sla_breach_pct
FROM fact_er_encounters
GROUP BY arrival_day_num, arrival_day_of_week, arrival_hour, shift_name
ORDER BY arrival_day_num, arrival_hour;


-- View 3: Department x Shift Benchmarks (Equivalent to Tableau FIXED LOD)
CREATE OR REPLACE VIEW v_department_shift_benchmarks AS
SELECT
    department,
    shift_name,
    COUNT(*) AS encounters,
    ROUND(AVG(wait_time_mins), 1) AS benchmark_avg_wait_mins,
    ROUND(MEDIAN(wait_time_mins), 1) AS median_wait_mins,
    ROUND(QUANTILE_CONT(wait_time_mins, 0.90), 1) AS p90_wait_mins,
    ROUND(AVG(sla_breach_flag) * 100.0, 2) AS sla_breach_pct,
    ROUND(AVG(bed_turnover_mins), 1) AS avg_bed_turnover_mins,
    ROUND(AVG(admitted_flag) * 100.0, 2) AS admission_rate_pct
FROM fact_er_encounters
GROUP BY department, shift_name
ORDER BY benchmark_avg_wait_mins DESC;


-- View 4: Acuity-Level SLA Risk Compliance
CREATE OR REPLACE VIEW v_acuity_sla_summary AS
SELECT
    triage_acuity,
    MAX(target_sla_mins) AS target_sla_mins,
    COUNT(*) AS encounters,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 2) AS share_pct,
    ROUND(MEDIAN(wait_time_mins), 1) AS median_wait_mins,
    ROUND(AVG(wait_time_mins), 1) AS avg_wait_mins,
    ROUND(AVG(sla_breach_flag) * 100.0, 2) AS sla_breach_pct,
    ROUND(AVG(admitted_flag) * 100.0, 2) AS admission_rate_pct,
    ROUND(AVG(patient_satisfaction_score), 2) AS avg_satisfaction_score
FROM fact_er_encounters
GROUP BY triage_acuity
ORDER BY target_sla_mins;


-- View 5: Peak Evening (18:00-22:00) Nurse-Staffing What-If Simulation (+0 to +3 Nurses)
CREATE OR REPLACE VIEW v_peak_evening_staffing_sim AS
WITH scenarios AS (
    SELECT 0 AS extra_nurses UNION ALL
    SELECT 1 UNION ALL
    SELECT 2 UNION ALL
    SELECT 3
),
sim_rows AS (
    SELECT
        s.extra_nurses,
        f.visit_id,
        f.triage_acuity,
        f.target_sla_mins,
        f.wait_time_mins AS baseline_wait_mins,
        CASE
            WHEN f.arrival_hour BETWEEN 18 AND 22
            THEN f.wait_time_mins * POWER(0.86, s.extra_nurses)
            ELSE f.wait_time_mins
        END AS simulated_wait_mins,
        (f.arrival_hour BETWEEN 18 AND 22) AS is_peak_evening
    FROM fact_er_encounters f
    CROSS JOIN scenarios s
)
SELECT
    extra_nurses,
    COUNT(*) FILTER (WHERE is_peak_evening) AS peak_evening_encounters,
    ROUND(AVG(simulated_wait_mins) FILTER (WHERE is_peak_evening), 1) AS peak_evening_avg_wait_mins,
    ROUND(MEDIAN(simulated_wait_mins) FILTER (WHERE is_peak_evening), 1) AS peak_evening_median_wait_mins,
    ROUND(AVG(CASE WHEN simulated_wait_mins > target_sla_mins THEN 1.0 ELSE 0.0 END) FILTER (WHERE is_peak_evening) * 100.0, 2) AS peak_evening_sla_breach_pct,
    ROUND(AVG(simulated_wait_mins), 1) AS overall_avg_wait_mins,
    ROUND(AVG(CASE WHEN simulated_wait_mins > target_sla_mins THEN 1.0 ELSE 0.0 END) * 100.0, 2) AS overall_sla_breach_pct
FROM sim_rows
GROUP BY extra_nurses
ORDER BY extra_nurses;
