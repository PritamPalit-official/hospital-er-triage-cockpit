"""Interactive Streamlit Hospital ER Triage, Bed-Turnover & Staffing Cockpit."""

from __future__ import annotations

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
import streamlit as st

from erkit.config import CLEAN_CSV_PATH, PEAK_SURGE_END_HOUR, PEAK_SURGE_START_HOUR
from erkit.engine import apply_tableau_lod_and_whatif, build_er_warehouse
from erkit.simulate import load_raw_er_encounters


st.set_page_config(
    page_title="Hospital ER Triage & Staffing Cockpit",
    page_icon="🏥",
    layout="wide",
)


@st.cache_data(show_spinner="Loading Hospital ER encounter warehouse...")
def load_er_data():
    if CLEAN_CSV_PATH.exists():
        fact = pd.read_csv(CLEAN_CSV_PATH, parse_dates=["arrival_ts", "arrival_date"])
        source = f"Pre-processed Tableau CSV ({CLEAN_CSV_PATH.name})"
    else:
        raw, source = load_raw_er_encounters()
        fact = build_er_warehouse(raw)["fact_er_encounters"]
    return fact, source


fact_df, data_source = load_er_data()

st.title("🏥 Hospital ER Triage, Bed-Turnover & Staffing Cockpit")
st.caption(f"Data Source: **{data_source}** | Total ER Encounters: **{len(fact_df):,}**")

with st.sidebar:
    st.header("🎛️ Tableau What-If & Filters")
    extra_nurses = st.slider("Extra Evening Triage Nurses (18:00–22:00)", min_value=0, max_value=3, value=2, step=1)
    selected_depts = st.multiselect(
        "Departments",
        sorted(fact_df["department"].unique()),
        default=sorted(fact_df["department"].unique()),
    )
    selected_acuity = st.multiselect(
        "Triage Acuity",
        ["Critical", "Urgent", "Semi-Urgent", "Non-Urgent"],
        default=["Critical", "Urgent", "Semi-Urgent", "Non-Urgent"],
    )

filtered = fact_df[
    fact_df["department"].isin(selected_depts) & fact_df["triage_acuity"].isin(selected_acuity)
]
sim_df = apply_tableau_lod_and_whatif(filtered, extra_evening_nurses=extra_nurses)
peak_mask = (sim_df["arrival_hour"] >= PEAK_SURGE_START_HOUR) & (sim_df["arrival_hour"] <= PEAK_SURGE_END_HOUR)

k1, k2, k3, k4 = st.columns(4)
k1.metric("Median Wait Time (Baseline)", f"{sim_df['wait_time_mins'].median():.1f} mins", f"Avg Bed Turnover: {sim_df['bed_turnover_mins'].mean():.1f}m")
k2.metric("Acuity-Adjusted SLA Breach", f"{sim_df['sla_breach_flag'].mean() * 100:.1f}%", "Weighted by Critical=15m / Urgent=30m")
k3.metric("Inpatient Admission Rate", f"{sim_df['admitted_flag'].mean() * 100:.1f}%", f"Avg Satisfaction: {sim_df['patient_satisfaction_score'].mean():.2f}/5")
if peak_mask.any():
    base_pk = sim_df.loc[peak_mask, "wait_time_mins"].mean()
    new_pk = sim_df.loc[peak_mask, "simulated_wait_mins"].mean()
    k4.metric(
        f"Peak 18–22h Wait (+{extra_nurses} Nurses)",
        f"{new_pk:.1f} mins",
        f"{new_pk - base_pk:+.1f} mins vs baseline",
    )

tab1, tab2, tab3 = st.tabs([
    "📈 Executive Triage Monitor",
    "🔥 Day × Hour Bottleneck Heatmap",
    "👩‍⚕️ Nurse-Staffing Simulator & FIXED LOD",
])

with tab1:
    monthly = (
        sim_df.groupby("arrival_month", as_index=False)
        .agg(
            encounters=("visit_id", "count"),
            median_wait=("wait_time_mins", "median"),
            sla_breach_pct=("sla_breach_flag", lambda s: s.mean() * 100.0),
            admission_pct=("admitted_flag", lambda s: s.mean() * 100.0),
        )
        .sort_values("arrival_month")
    )
    fig, ax1 = plt.subplots(figsize=(11, 4.2))
    ax1.plot(monthly["arrival_month"], monthly["median_wait"], marker="o", color="#1d4ed8", label="Median Wait (mins)")
    ax1.set_ylabel("Median Wait (mins)", color="#1d4ed8")
    ax1.tick_params(axis="x", rotation=35)
    ax2 = ax1.twinx()
    ax2.plot(monthly["arrival_month"], monthly["sla_breach_pct"], marker="s", linestyle="--", color="#dc2626", label="SLA Breach (%)")
    ax2.set_ylabel("SLA Breach (%)", color="#dc2626")
    st.pyplot(fig)

    acuity_tbl = (
        sim_df.groupby("triage_acuity", as_index=False)
        .agg(
            encounters=("visit_id", "count"),
            target_sla_mins=("target_sla_mins", "max"),
            median_wait_mins=("wait_time_mins", "median"),
            sla_breach_pct=("sla_breach_flag", lambda s: round(s.mean() * 100.0, 2)),
            simulated_breach_pct=("simulated_sla_breach_flag", lambda s: round(s.mean() * 100.0, 2)),
            admission_rate_pct=("admitted_flag", lambda s: round(s.mean() * 100.0, 2)),
        )
        .sort_values("target_sla_mins")
    )
    st.dataframe(acuity_tbl, use_container_width=True, hide_index=True)

with tab2:
    day_order = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    hm = (
        sim_df.groupby(["arrival_day_of_week", "arrival_hour"], as_index=False)
        .agg(breach_pct=("simulated_sla_breach_flag", lambda s: s.mean() * 100.0))
        .pivot(index="arrival_day_of_week", columns="arrival_hour", values="breach_pct")
        .reindex([d for d in day_order if d in sim_df["arrival_day_of_week"].unique()])
    )
    fig_hm, ax_hm = plt.subplots(figsize=(12.5, 4.4))
    sns.heatmap(hm, cmap="YlOrRd", annot=True, fmt=".0f", annot_kws={"size": 7.5}, ax=ax_hm)
    ax_hm.set_title(f"Simulated Day × Hour SLA Breach % (+{extra_nurses} Extra Evening Nurses)")
    st.pyplot(fig_hm)

with tab3:
    lod_tbl = (
        sim_df.groupby(["department", "shift_name"], as_index=False)
        .agg(
            encounters=("visit_id", "count"),
            benchmark_avg_wait=("dept_shift_benchmark_wait", "first"),
            simulated_avg_wait=("simulated_wait_mins", "mean"),
            baseline_breach_pct=("sla_breach_flag", lambda s: round(s.mean() * 100.0, 2)),
            simulated_breach_pct=("simulated_sla_breach_flag", lambda s: round(s.mean() * 100.0, 2)),
            avg_bed_turnover=("bed_turnover_mins", "mean"),
        )
        .round(1)
        .sort_values("benchmark_avg_wait", ascending=False)
    )
    st.dataframe(lod_tbl, use_container_width=True, hide_index=True)
