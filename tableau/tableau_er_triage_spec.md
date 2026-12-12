# Tableau Public Dashboard & LOD Specification (`er_triage_cockpit`)

## 1. Data Connection
1. Open **Tableau Public** (Desktop Edition) -> Connect -> Text File -> select `data/er_encounters_clean.csv`.
2. Verify `Arrival Date` (`Date`), `Arrival Hour` (`Number (whole)`), `Wait Time Mins` (`Number (decimal)`), `Target Sla Mins` (`Number (whole)`), and `Sla Breach Flag` (`Number (whole)`).

---

## 2. Parameters & Calculated Fields

### Parameter: `[Extra Evening Nurses]`
* **Data type:** Integer
* **Current value:** `2`
* **Allowable values:** Range -> Minimum `0`, Maximum `3`, Step size `1`

### Calculated Field 1: `Department-Shift Benchmark Wait Time` (FIXED LOD)
```tableau
{FIXED [Department], [Shift Name] : AVG([Wait Time Mins])}
```

### Calculated Field 2: `Variance vs. Department-Shift Average`
```tableau
[Wait Time Mins] - [Department-Shift Benchmark Wait Time]
```

### Calculated Field 3: `Simulated Wait Time (Mins)`
```tableau
IF [Arrival Hour] >= 18 AND [Arrival Hour] <= 22 THEN
    [Wait Time Mins] * POWER(0.86, [Extra Evening Nurses])
ELSE
    [Wait Time Mins]
END
```

### Calculated Field 4: `Simulated SLA Breach Flag`
```tableau
IF [Simulated Wait Time (Mins)] > [Target Sla Mins] THEN 1 ELSE 0 END
```

---

## 3. Three-View Dashboard Architecture

1. **View 1 — Executive Triage Monitor:**
   * KPI Cards: `MEDIAN([Wait Time Mins])`, `AVG([Sla Breach Flag])`, `AVG([Admitted Flag])`, and `AVG([Bed Turnover Mins])`.
   * Monthly sparkline trends using `DATETRUNC('month', [Arrival Date])` split by `Triage Acuity`.
2. **View 2 — Day × Hour Bottleneck Heatmap:**
   * Columns: `Arrival Hour` (`0..23`), Rows: `Arrival Day Of Week` (`Mon`–`Sun`).
   * Color: `AVG([Sla Breach Flag])` highlighting peak surge windows (`18:00–22:00`).
3. **View 3 — Interactive Nurse-Staffing Simulator:**
   * Side-by-side comparison of Baseline `AVG([Wait Time Mins])` vs. `AVG([Simulated Wait Time (Mins)])` filtered to `Arrival Hour >= 18 AND Arrival Hour <= 22`, controlled live by slider `[Extra Evening Nurses]` (`0` to `+3`).
