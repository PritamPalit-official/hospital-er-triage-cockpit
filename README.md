# Hospital Emergency Room (ER) Triage & Bed-Turnover Cockpit

[![CI](https://github.com/PritamPalit-official/hospital-er-triage-cockpit/actions/workflows/ci.yml/badge.svg)](https://github.com/PritamPalit-official/hospital-er-triage-cockpit/actions/workflows/ci.yml)
![SQL](https://img.shields.io/badge/SQL-DuckDB%202.0-yellow)
![Tableau](https://img.shields.io/badge/BI-Tableau%20Public%20LOD-E97627)
![Streamlit](https://img.shields.io/badge/App-Streamlit-FF4B4B)

**Live Streamlit App:** [https://pritampalit-official-hospital-er-triage-cockpit-app-lt53bf.streamlit.app/](https://pritampalit-official-hospital-er-triage-cockpit-app-lt53bf.streamlit.app/)

An end-to-end clinical operations warehouse and interactive staffing cockpit analyzing **25,000 hospital Emergency Room encounters** across 12 full months (`2025-01` – `2025-12`). Raw timestamps are standardized in DuckDB SQL (`sql/prep_er_encounters.sql`) into clinical 8-hour shifts (`Morning 07-15`, `Evening 15-23`, `Night 23-07`) with **acuity-adjusted SLA targets** (`15m` Critical, `30m` Urgent, `60m` Semi-Urgent, `120m` Non-Urgent), feeding **Tableau Public FIXED LOD views**, a **Peak Evening Staffing Simulator (`+0` to `+3` triage nurses)**, and an interactive **Streamlit** dashboard.

> **Dataset & Tableau Public Instructions:** Place any Kaggle Hospital ER CSV in `data/raw/er_encounters_raw.csv` to rebuild from raw patient logs; otherwise [`erkit/simulate.py`](erkit/simulate.py) generates the deterministic **25,000-encounter (`seed=42`)** clean warehouse export directly at [`data/er_encounters_clean.csv`](data/er_encounters_clean.csv). Follow [`tableau/tableau_er_triage_spec.md`](tableau/tableau_er_triage_spec.md) to import `data/er_encounters_clean.csv` into **Tableau Public** and publish Views 1–3 with live Parameters and FIXED LOD expressions.

---

## 1. Executive Triage KPIs & Acuity SLA Breakdown

Overall hospital performance across `25,000` ER encounters (`assets/readout_snapshot.json`):
* **Median Wait Time:** **`45.6 mins`** (Mean: `55.9 mins`)
* **Acuity-Adjusted SLA Breach Rate:** **`46.99%`**
* **Inpatient Admission Rate:** **`26.92%`** | **Mean Bed-Turnover Time:** **`30.9 mins`** | **Avg Satisfaction:** **`4.03 / 5.0`**

| Triage Acuity | Target SLA | Encounters | Share | Median Wait | Avg Wait | SLA Breach Rate | Inpatient Admit Rate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **Critical** | `15 mins` | `2,929` | `11.72%` | `14.2m` | `15.7m` | `44.79%` | **`68.04%`** |
| **Urgent** | `30 mins` | `8,458` | `33.83%` | `32.8m` | `35.9m` | **`57.25%`** | `37.70%` |
| **Semi-Urgent** | `60 mins` | `9,147` | `36.59%` | `57.0m` | `62.7m` | `45.50%` | `14.28%` |
| **Non-Urgent** | `120 mins` | `4,466` | `17.86%` | `98.3m` | `106.4m` | `32.06%` | `5.42%` |

![Monthly ER Median Wait & Acuity SLA Trends](images/executive_triage_trends.png)

---

## 2. Day × Hour Bottleneck Heatmap (`18:00–22:00` Evening Surge)

Isolating day-of-week and hour-of-day cohorts reveals severe evening triage saturation across **`18:00–22:00`** (`8,634` encounters), peaking on **Friday at `20:00`** (**`82.37%` SLA breach rate**, `61.7m` median wait across `295` visits) and Monday at `20:00` (`80%` breach rate), whereas overnight hours (`23:00–06:59`) maintain `~6%–15%` breach rates across most departments.

![Day of Week x Arrival Hour SLA Breach Heatmap](images/day_hour_bottleneck_heatmap.png)

---

## 3. Tableau FIXED LOD Benchmarks & Nurse-Staffing What-If Simulator

Using the Tableau Parameter **`[Extra Evening Nurses]`** (`0` to `+3`, reducing peak `18:00–22:00` wait times by `POWER(0.86, [Extra Evening Nurses])`), reallocating **`+2` triage nurses** from low-volume Night shifts to peak Evening hours cuts average peak wait by **`18.5 mins`** and slashes peak SLA breaches by **`29.58` percentage points**:

| Evening Staffing Scenario (`18:00–22:00`) | Peak Mean Wait | Peak Median Wait | Peak Evening SLA Breach | Overall Hospital SLA Breach |
| --- | --- | --- | --- | --- |
| **Baseline (`+0` Extra Nurses)** | `71.1 mins` | `59.8 mins` | **`72.56%`** | `46.99%` |
| **`+1` Evening Triage Nurse** | `61.2 mins` | `51.4 mins` | `58.44%` | `42.12%` |
| **`+2` Evening Triage Nurses (Recommended)** | **`52.6 mins`** (`-18.5m`) | `44.2 mins` | **`42.98%`** (`-29.58 pts`) | **`36.78%`** |
| **`+3` Evening Triage Nurses** | `45.3 mins` | `38.0 mins` | `29.00%` | `31.95%` |

Department-shift FIXED LOD benchmarks confirm **Emergency (`72.9m` Evening vs `40.6m`–`52.4m` off-peak)** and **Cardiology (`70.5m` Evening)** carry the heaviest shift-adjusted congestion.

![Peak Evening Nurse-Staffing Simulation and Department Shift Benchmarks](images/nurse_staffing_simulation.png)

---

## 4. Repository Structure

```text
hospital-er-triage-cockpit/
├── .github/workflows/ci.yml        # GitHub Actions CI running pytest
├── assets/
│   └── readout_snapshot.json       # Verified KPIs, heatmap peak & +2 nurse simulation metrics
├── data/
│   ├── raw/.gitkeep                # Optional drop-in Kaggle ER CSV
│   └── er_encounters_clean.csv     # 25,000-row standardized encounter mart for Tableau Public
├── erkit/
│   ├── config.py                   # Clinical shifts, acuity SLA targets & surge hours
│   ├── simulate.py                 # Raw loader + deterministic 25k ER dataset generator
│   ├── engine.py                   # DuckDB SQL builder & Tableau FIXED LOD / What-If logic
│   └── pipeline.py                 # End-to-end pipeline exporting CSV, JSON & PNG visuals
├── images/                         # Auto-generated matplotlib/seaborn PNG charts
├── sql/
│   └── prep_er_encounters.sql      # Clinical shift, acuity SLA & 5 bottleneck SQL views
├── tableau/
│   └── tableau_er_triage_spec.md   # Tableau Public LOD formulas, Parameter & 3-view guide
├── tests/
│   └── test_er_engine.py           # Unit tests for shifts, SLAs, LOD & 0.86^N simulation
├── app.py                          # Interactive Streamlit ER Triage & Staffing Cockpit
├── pytest.ini
└── requirements.txt
```

---

## 5. Quickstart

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate | macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

# 1. Execute DuckDB SQL prep, export data/er_encounters_clean.csv & regenerate PNG charts
python -m erkit.pipeline

# 2. Verify shift boundaries, acuity SLA flags, LODs & staffing parameter math
pytest -v

# 3. Launch Interactive Streamlit Triage & Staffing Cockpit
streamlit run app.py
```
