"""End-to-end ER Triage & Staffing Cockpit pipeline exporting CSVs, JSON, and PNG charts."""

from __future__ import annotations

import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

from .config import ASSETS_DIR, CLEAN_CSV_PATH, DATA_DIR, IMAGES_DIR, SNAPSHOT_JSON
from .engine import build_er_warehouse
from .simulate import load_raw_er_encounters


def _plot_executive_trends(exec_df: pd.DataFrame, acuity_df: pd.DataFrame, out_path: Path) -> None:
    """Plot monthly executive KPI trends alongside acuity-adjusted SLA breach rates."""
    sns.set_theme(style="whitegrid")
    fig, axes = plt.subplots(1, 2, figsize=(13.6, 5.2), dpi=180)

    months = exec_df["arrival_month"]
    axes[0].plot(months, exec_df["median_wait_mins"], marker="o", color="#1d4ed8", linewidth=2.2, label="Median Wait Time (mins)")
    axes[0].set_title("Monthly ER Median Wait & SLA Breach Trend", fontweight="bold")
    axes[0].set_ylabel("Median Wait Time (mins)", color="#1d4ed8")
    axes[0].tick_params(axis="x", rotation=35)

    ax2 = axes[0].twinx()
    ax2.plot(months, exec_df["sla_breach_pct"], marker="s", linestyle="--", color="#dc2626", linewidth=2.0, label="Acuity-Adjusted SLA Breach (%)")
    ax2.set_ylabel("SLA Breach Rate (%)", color="#dc2626")
    ax2.grid(False)

    l1, lb1 = axes[0].get_legend_handles_labels()
    l2, lb2 = ax2.get_legend_handles_labels()
    axes[0].legend(l1 + l2, lb1 + lb2, loc="lower left")

    order = ["Critical", "Urgent", "Semi-Urgent", "Non-Urgent"]
    acuity_ord = acuity_df.set_index("triage_acuity").loc[order].reset_index()
    bar_colors = ["#b91c1c", "#ea580c", "#d97706", "#2563eb"]
    axes[1].bar(acuity_ord["triage_acuity"], acuity_ord["sla_breach_pct"], color=bar_colors, alpha=0.9)
    for i, r in acuity_ord.iterrows():
        axes[1].text(i, r["sla_breach_pct"] + 1.0, f"{r['sla_breach_pct']:.1f}%\n(SLA {int(r['target_sla_mins'])}m)", ha="center", va="bottom", fontsize=8.5)
    axes[1].set_ylim(0, max(acuity_ord["sla_breach_pct"].max() * 1.24, 50))
    axes[1].set_title("Acuity-Adjusted SLA Breach Rate & Target Thresholds", fontweight="bold")
    axes[1].set_xlabel("Triage Acuity Tier")
    axes[1].set_ylabel("SLA Breach Rate (%)")

    plt.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def _plot_day_hour_heatmap(heatmap_df: pd.DataFrame, out_path: Path) -> None:
    """Plot Day of Week x Arrival Hour matrix highlighting peak evening surge breaches."""
    sns.set_theme(style="white")
    day_order = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    pivot = (
        heatmap_df.pivot(index="arrival_day_of_week", columns="arrival_hour", values="sla_breach_pct")
        .reindex(day_order)
    )

    fig, ax = plt.subplots(figsize=(14.0, 5.0), dpi=180)
    sns.heatmap(
        pivot,
        cmap="YlOrRd",
        annot=True,
        fmt=".0f",
        annot_kws={"size": 7.5},
        cbar_kws={"label": "SLA Breach Rate (%)"},
        ax=ax,
    )
    # Highlight the 18:00-22:00 evening staffing surge window cleanly
    ax.axvspan(18, 23, facecolor="none", edgecolor="#111827", linewidth=2.2, linestyle="--")
    ax.text(20.5, -0.35, "Peak Evening Surge (18:00–22:00)", ha="center", va="bottom", fontweight="bold", fontsize=9.5, color="#111827")
    ax.set_title("ER Bottleneck Heatmap: Day of Week × Arrival Hour (SLA Breach %)", fontweight="bold", pad=32)
    ax.set_xlabel("Arrival Hour of Day (00:00 – 23:00)")
    ax.set_ylabel("Day of Week")

    plt.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def _plot_staffing_and_departments(
    sim_df: pd.DataFrame,
    dept_shift_df: pd.DataFrame,
    out_path: Path,
) -> None:
    """Plot +0..+3 Nurse Staffing What-If simulation and Department x Shift LOD benchmark."""
    sns.set_theme(style="whitegrid")
    fig, axes = plt.subplots(1, 2, figsize=(13.6, 5.2), dpi=180)

    nurses = sim_df["extra_nurses"].astype(str).apply(lambda x: f"+{x} Nurses" if x != "0" else "Baseline (+0)")
    x_pos = np.arange(len(sim_df))
    axes[0].bar(x_pos, sim_df["peak_evening_avg_wait_mins"], color=["#64748b", "#3b82f6", "#0f766e", "#047857"], alpha=0.88)
    for i, val in enumerate(sim_df["peak_evening_avg_wait_mins"]):
        axes[0].text(i, 6.0, f"{val:.1f}m", ha="center", va="bottom", fontsize=9.5, fontweight="bold", color="white")
    axes[0].set_xticks(x_pos)
    axes[0].set_xticklabels(nurses)
    axes[0].set_ylim(0, sim_df["peak_evening_avg_wait_mins"].max() * 1.25)
    axes[0].set_title("Peak Evening (18:00–22:00) Staffing What-If Simulator", fontweight="bold")
    axes[0].set_ylabel("Peak Evening Mean Wait (mins)")

    ax2 = axes[0].twinx()
    ax2.plot(x_pos, sim_df["peak_evening_sla_breach_pct"], color="#dc2626", marker="o", linewidth=2.4, label="Peak SLA Breach %")
    ax2.set_ylabel("Peak Evening SLA Breach (%)", color="#dc2626")
    ax2.set_ylim(0, max(sim_df["peak_evening_sla_breach_pct"].max() * 1.22, 88))
    ax2.grid(False)
    for i, bval in enumerate(sim_df["peak_evening_sla_breach_pct"]):
        ax2.text(
            i,
            bval + 3.2,
            f"{bval:.1f}%",
            ha="center",
            va="bottom",
            fontsize=8.5,
            color="#b91c1c",
            fontweight="bold",
            bbox={"boxstyle": "round,pad=0.18", "fc": "white", "ec": "#fca5a5", "alpha": 0.92},
        )

    pivot_dept = dept_shift_df.pivot(index="department", columns="shift_name", values="benchmark_avg_wait_mins")[
        ["Morning 07-15", "Evening 15-23", "Night 23-07"]
    ]
    pivot_dept.sort_values("Evening 15-23", ascending=True).plot(
        kind="barh",
        ax=axes[1],
        color=["#2563eb", "#dc2626", "#64748b"],
    )
    axes[1].set_xlim(0, 94)
    axes[1].set_title("FIXED LOD Benchmark Wait Time: Department × Clinical Shift", fontweight="bold")
    axes[1].set_xlabel("Average Wait Time (mins)")
    axes[1].set_ylabel("Department")
    axes[1].legend(title="Clinical Shift", loc="lower right")

    plt.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def run_pipeline() -> dict:
    """Execute SQL transformations, export Tableau CSV, generate PNG visuals & readout JSON."""
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    raw_df, data_source = load_raw_er_encounters()
    marts = build_er_warehouse(raw_df)

    fact_df = marts["fact_er_encounters"]
    exec_df = marts["executive_kpis"]
    heatmap_df = marts["day_hour_heatmap"]
    dept_shift_df = marts["department_shift_benchmarks"]
    acuity_df = marts["acuity_sla_summary"]
    sim_df = marts["staffing_simulation"]

    # Save Tableau-ready clean encounters CSV directly in data/
    fact_df.to_csv(CLEAN_CSV_PATH, index=False)

    # Generate high-res visual deliverables
    _plot_executive_trends(exec_df, acuity_df, IMAGES_DIR / "executive_triage_trends.png")
    _plot_day_hour_heatmap(heatmap_df, IMAGES_DIR / "day_hour_bottleneck_heatmap.png")
    _plot_staffing_and_departments(sim_df, dept_shift_df, IMAGES_DIR / "nurse_staffing_simulation.png")

    # Compute executive summary KPIs
    peak_row = heatmap_df.sort_values("sla_breach_pct", ascending=False).iloc[0]
    sim0 = sim_df.loc[sim_df["extra_nurses"] == 0].iloc[0]
    sim2 = sim_df.loc[sim_df["extra_nurses"] == 2].iloc[0]

    snapshot = {
        "data_source": data_source,
        "total_encounters": int(len(fact_df)),
        "executive_overall": {
            "median_wait_mins": round(float(fact_df["wait_time_mins"].median()), 1),
            "avg_wait_mins": round(float(fact_df["wait_time_mins"].mean()), 1),
            "sla_breach_pct": round(float(fact_df["sla_breach_flag"].mean()) * 100.0, 2),
            "admission_rate_pct": round(float(fact_df["admitted_flag"].mean()) * 100.0, 2),
            "avg_bed_turnover_mins": round(float(fact_df["bed_turnover_mins"].mean()), 1),
            "avg_satisfaction_score": round(float(fact_df["patient_satisfaction_score"].mean()), 2),
        },
        "worst_day_hour_slot": {
            "day": str(peak_row["arrival_day_of_week"]),
            "hour": int(peak_row["arrival_hour"]),
            "shift": str(peak_row["shift_name"]),
            "encounters": int(peak_row["encounters"]),
            "sla_breach_pct": float(peak_row["sla_breach_pct"]),
            "median_wait_mins": float(peak_row["median_wait_mins"]),
        },
        "staffing_reallocation_plus2": {
            "peak_evening_encounters": int(sim0["peak_evening_encounters"]),
            "baseline_peak_wait_mins": float(sim0["peak_evening_avg_wait_mins"]),
            "projected_peak_wait_mins": float(sim2["peak_evening_avg_wait_mins"]),
            "wait_time_drop_mins": round(float(sim0["peak_evening_avg_wait_mins"] - sim2["peak_evening_avg_wait_mins"]), 1),
            "baseline_peak_breach_pct": float(sim0["peak_evening_sla_breach_pct"]),
            "projected_peak_breach_pct": float(sim2["peak_evening_sla_breach_pct"]),
            "breach_pct_point_reduction": round(float(sim0["peak_evening_sla_breach_pct"] - sim2["peak_evening_sla_breach_pct"]), 2),
        },
        "acuity_sla_summary": acuity_df.to_dict(orient="records"),
        "department_shift_benchmarks": dept_shift_df.to_dict(orient="records"),
        "staffing_simulation_table": sim_df.to_dict(orient="records"),
        "monthly_trends": exec_df.to_dict(orient="records"),
    }

    with open(SNAPSHOT_JSON, "w", encoding="utf-8") as f:
        json.dump(snapshot, f, indent=2)

    return snapshot


if __name__ == "__main__":
    res = run_pipeline()
    ov = res["executive_overall"]
    sim = res["staffing_reallocation_plus2"]
    print(f"Source: {res['data_source']} | Encounters: {res['total_encounters']:,}")
    print(f"Median Wait: {ov['median_wait_mins']}m | Overall SLA Breach: {ov['sla_breach_pct']}% | Admit Rate: {ov['admission_rate_pct']}%")
    print(f"Peak +2 Nurses Sim -> Avg Wait: {sim['baseline_peak_wait_mins']}m -> {sim['projected_peak_wait_mins']}m | Breach: {sim['baseline_peak_breach_pct']}% -> {sim['projected_peak_breach_pct']}%")
