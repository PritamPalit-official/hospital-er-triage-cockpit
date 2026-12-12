"""DuckDB execution engine for ER triage marts, LOD benchmarks, and staffing simulations."""

from __future__ import annotations

import duckdb
import numpy as np
import pandas as pd

from .config import (
    NURSE_WAIT_REDUCTION_FACTOR,
    PEAK_SURGE_END_HOUR,
    PEAK_SURGE_START_HOUR,
    SQL_DIR,
)


def build_er_warehouse(raw_df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Run sql/prep_er_encounters.sql in memory via DuckDB and return clean marts + views."""
    sql_script = (SQL_DIR / "prep_er_encounters.sql").read_text(encoding="utf-8")
    con = duckdb.connect(database=":memory:")
    con.register("raw_er_encounters", raw_df)
    con.execute(sql_script)

    outputs = {
        "fact_er_encounters": con.execute("SELECT * FROM fact_er_encounters ORDER BY arrival_ts").df(),
        "executive_kpis": con.execute("SELECT * FROM v_executive_triage_kpis").df(),
        "day_hour_heatmap": con.execute("SELECT * FROM v_day_hour_bottleneck_heatmap").df(),
        "department_shift_benchmarks": con.execute("SELECT * FROM v_department_shift_benchmarks").df(),
        "acuity_sla_summary": con.execute("SELECT * FROM v_acuity_sla_summary").df(),
        "staffing_simulation": con.execute("SELECT * FROM v_peak_evening_staffing_sim").df(),
    }
    con.close()
    return outputs


def apply_tableau_lod_and_whatif(
    fact_df: pd.DataFrame,
    extra_evening_nurses: int = 0,
) -> pd.DataFrame:
    """
    Replicate the exact Tableau FIXED LOD benchmark and peak-evening parameter formula:
      1) FIXED [Department], [Shift Name] : AVG([Wait Time Mins])
      2) Variance = Wait Time - Department-Shift Benchmark
      3) Simulated Wait = Wait * POWER(0.86, Extra_Nurses) when Arrival Hour in [18, 22]
    """
    df = fact_df.copy()
    df["dept_shift_benchmark_wait"] = (
        df.groupby(["department", "shift_name"])["wait_time_mins"]
        .transform("mean")
        .round(1)
    )
    df["variance_vs_benchmark"] = (df["wait_time_mins"] - df["dept_shift_benchmark_wait"]).round(1)

    in_peak = (df["arrival_hour"] >= PEAK_SURGE_START_HOUR) & (df["arrival_hour"] <= PEAK_SURGE_END_HOUR)
    factor = NURSE_WAIT_REDUCTION_FACTOR ** max(int(extra_evening_nurses), 0)
    df["simulated_wait_mins"] = np.where(
        in_peak,
        np.round(df["wait_time_mins"] * factor, 1),
        df["wait_time_mins"],
    )
    df["simulated_sla_breach_flag"] = (df["simulated_wait_mins"] > df["target_sla_mins"]).astype(int)
    return df
