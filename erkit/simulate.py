"""ER encounter ingestion (Kaggle CSV auto-detect) and realistic offline generator."""

from __future__ import annotations

from pathlib import Path
import numpy as np
import pandas as pd

from .config import (
    AGE_GROUPS,
    DEPARTMENTS,
    RANDOM_STATE,
    RAW_CSV_PATH,
    SIMULATED_ENCOUNTERS,
)


def simulate_er_encounters(
    n_rows: int = SIMULATED_ENCOUNTERS,
    seed: int = RANDOM_STATE,
) -> pd.DataFrame:
    """
    Generate a deterministic 25,000-encounter Hospital ER log spanning 12 months
    with realistic 18:00-22:00 evening staffing bottlenecks and acuity risk gradients.
    """
    rng = np.random.default_rng(seed)

    # Hourly arrival weights creating realistic evening surge (18-22) and quiet night (00-06)
    hour_weights = np.array([
        0.015, 0.012, 0.010, 0.010, 0.011, 0.014, 0.022, 0.036,  # 00-07
        0.044, 0.048, 0.052, 0.054, 0.050, 0.047, 0.046, 0.052,  # 08-15
        0.056, 0.062, 0.078, 0.084, 0.080, 0.064, 0.044, 0.029,  # 16-23
    ])
    hour_probs = hour_weights / hour_weights.sum()

    # Distribute dates across 2025 with Monday/Friday/Sunday surge weighting
    dates = pd.date_range("2025-01-01", "2025-12-31", freq="D")
    dow_weights = np.array([1.15, 0.98, 0.94, 0.95, 1.12, 0.92, 1.08])  # Mon..Sun
    date_weights = np.array([dow_weights[d.day_of_week] * (1.0 + 0.08 * np.sin(2 * np.pi * d.day_of_year / 365.0)) for d in dates])
    date_probs = date_weights / date_weights.sum()

    chosen_dates = rng.choice(dates, size=n_rows, p=date_probs)
    chosen_hours = rng.choice(np.arange(24), size=n_rows, p=hour_probs)
    chosen_mins = rng.integers(0, 60, size=n_rows)

    arrival_ts = pd.to_datetime(chosen_dates) + pd.to_timedelta(chosen_hours, unit="h") + pd.to_timedelta(chosen_mins, unit="m")

    # Triage acuity & departments
    acuities = np.array(["Critical", "Urgent", "Semi-Urgent", "Non-Urgent"])
    acuity_probs = np.array([0.12, 0.34, 0.36, 0.18])
    triage_acuity = rng.choice(acuities, size=n_rows, p=acuity_probs)

    dept_probs = np.array([0.30, 0.18, 0.14, 0.12, 0.16, 0.10])
    department = rng.choice(DEPARTMENTS, size=n_rows, p=dept_probs)

    age_probs = np.array([0.14, 0.23, 0.26, 0.23, 0.14])
    age_group = rng.choice(AGE_GROUPS, size=n_rows, p=age_probs)

    # Patient IDs (~18,500 distinct patients so repeat ER visits occur naturally)
    patient_nums = rng.integers(10_000, 28_500, size=n_rows)
    patient_id = [f"PAT-{p}" for p in patient_nums]
    visit_id = [f"ER-{i + 1:06d}" for i in range(n_rows)]

    # Base clinical wait time by acuity + shift/evening surge multiplier + dept friction
    base_wait_map = {
        "Critical": 11.5,
        "Urgent": 26.5,
        "Semi-Urgent": 46.0,
        "Non-Urgent": 78.0,
    }
    dept_mult_map = {
        "Emergency": 1.18,
        "Cardiology": 1.14,
        "Neurology": 1.09,
        "Orthopedics": 1.02,
        "General Practice": 0.94,
        "Pediatrics": 0.88,
    }

    base_waits = np.array([base_wait_map[a] for a in triage_acuity])
    dept_mult = np.array([dept_mult_map[d] for d in department])

    # Shift congestion: Peak evening surge (18:00-22:00) stretches triage queues by +48%
    # while low-volume night shift (23:00-06:59) clears faster (~0.76x)
    shift_mult = np.ones(n_rows)
    is_evening_shoulder = (chosen_hours >= 15) & (chosen_hours < 18)
    is_peak_surge = (chosen_hours >= 18) & (chosen_hours <= 22)
    is_night = (chosen_hours >= 23) | (chosen_hours < 7)
    shift_mult[is_evening_shoulder] = 1.16
    shift_mult[is_peak_surge] = 1.48
    shift_mult[is_night] = 0.76

    # Monday / Friday / Sunday surges add ~10% extra queue latency
    is_busy_day = np.isin(pd.to_datetime(chosen_dates).day_of_week, [0, 4, 6])
    dow_mult = np.where(is_busy_day, 1.08, 0.97)

    raw_wait = base_waits * dept_mult * shift_mult * dow_mult * rng.lognormal(mean=0.0, sigma=0.36, size=n_rows)
    wait_time_mins = np.clip(np.round(raw_wait, 1), 2.0, 240.0)

    # Bed-turnover time (minutes from discharge/admit to sanitized bed readiness)
    bed_base = np.where(np.isin(triage_acuity, ["Critical", "Urgent"]), 34.0, 25.0)
    bed_turnover_mins = np.clip(
        np.round(bed_base * np.where(is_peak_surge, 1.24, 0.96) + rng.normal(0.0, 7.5, size=n_rows), 1),
        12.0,
        95.0,
    )

    # Admission likelihood by acuity + older age
    admit_base = np.where(
        triage_acuity == "Critical", 0.66,
        np.where(triage_acuity == "Urgent", 0.34, np.where(triage_acuity == "Semi-Urgent", 0.11, 0.02))
    )
    age_boost = np.where(np.isin(age_group, ["55-74", "75+"]), 0.09, 0.0)
    admit_probs = np.clip(admit_base + age_boost, 0.01, 0.92)
    admitted_flag = rng.binomial(1, admit_probs).astype(int)

    # Satisfaction score (1.0-5.0): penalized heavily when wait_time exceeds acuity SLA
    sla_limits = np.where(
        triage_acuity == "Critical", 15.0,
        np.where(triage_acuity == "Urgent", 30.0, np.where(triage_acuity == "Semi-Urgent", 60.0, 120.0))
    )
    sla_excess = np.maximum(wait_time_mins - sla_limits, 0.0) / sla_limits
    sat_raw = 4.45 - 0.88 * np.minimum(sla_excess, 2.2) - 0.004 * wait_time_mins + rng.normal(0.0, 0.35, size=n_rows)
    patient_satisfaction_score = np.clip(np.round(sat_raw, 2), 1.0, 5.0)

    df = pd.DataFrame(
        {
            "visit_id": visit_id,
            "patient_id": patient_id,
            "arrival_ts": arrival_ts,
            "department": department,
            "triage_acuity": triage_acuity,
            "age_group": age_group,
            "wait_time_mins": wait_time_mins,
            "bed_turnover_mins": bed_turnover_mins,
            "patient_satisfaction_score": patient_satisfaction_score,
            "admitted_flag": admitted_flag,
        }
    )
    return df.sort_values("arrival_ts").reset_index(drop=True)


def load_raw_er_encounters(raw_path: Path | None = None) -> tuple[pd.DataFrame, str]:
    """Load real Hospital ER CSV from data/raw if present, else generate deterministic simulation."""
    target_path = raw_path or RAW_CSV_PATH
    if target_path.exists():
        df = pd.read_csv(target_path)
        return df, f"Local Hospital ER CSV ({target_path.name})"
    return simulate_er_encounters(), "Simulated 25k Hospital ER Encounters (12-Month Clinical Schema, seed=42)"
