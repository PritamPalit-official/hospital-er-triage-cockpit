"""Pytest suite verifying clinical shift mapping, acuity SLAs, FIXED LODs, and staffing simulation."""

from __future__ import annotations

import numpy as np
import pandas as pd

from erkit.engine import apply_tableau_lod_and_whatif, build_er_warehouse
from erkit.simulate import simulate_er_encounters


def test_shift_categorization_and_acuity_sla_mapping():
    """Verify exact 8-hour shift mapping and acuity-specific wait SLA flags."""
    sample = pd.DataFrame(
        {
            "visit_id": ["V1", "V2", "V3", "V4"],
            "patient_id": ["P1", "P2", "P3", "P4"],
            "arrival_ts": [
                "2025-05-10 08:15:00",  # Morning
                "2025-05-10 19:45:00",  # Evening (peak 18-22)
                "2025-05-10 23:30:00",  # Night
                "2025-05-11 03:10:00",  # Night
            ],
            "department": ["Emergency", "Cardiology", "Orthopedics", "Pediatrics"],
            "triage_acuity": ["Critical", "Urgent", "Semi-Urgent", "Non-Urgent"],
            "age_group": ["55-74", "35-54", "18-34", "0-17"],
            "wait_time_mins": [18.0, 29.0, 75.0, 90.0],
            "bed_turnover_mins": [35.0, 28.0, 22.0, 20.0],
            "patient_satisfaction_score": [3.5, 4.4, 3.1, 4.6],
            "admitted_flag": [1, 0, 0, 0],
        }
    )

    marts = build_er_warehouse(sample)
    fact = marts["fact_er_encounters"].sort_values("visit_id").reset_index(drop=True)

    assert list(fact["shift_name"]) == ["Morning 07-15", "Evening 15-23", "Night 23-07", "Night 23-07"]
    assert list(fact["target_sla_mins"]) == [15, 30, 60, 120]
    assert list(fact["sla_breach_flag"]) == [1, 0, 1, 0]


def test_tableau_lod_benchmark_and_evening_staffing_parameter():
    """Confirm +2 Evening Nurses lowers 18-22 wait times by 0.86^2 while leaving other hours intact."""
    raw = simulate_er_encounters(n_rows=3_000, seed=7)
    marts = build_er_warehouse(raw)
    fact = marts["fact_er_encounters"]

    sim0 = apply_tableau_lod_and_whatif(fact, extra_evening_nurses=0)
    sim2 = apply_tableau_lod_and_whatif(fact, extra_evening_nurses=2)

    peak_mask = (fact["arrival_hour"] >= 18) & (fact["arrival_hour"] <= 22)
    offpeak_mask = ~peak_mask

    expected_peak = np.round(sim0.loc[peak_mask, "wait_time_mins"] * (0.86 ** 2), 1)
    assert np.allclose(sim2.loc[peak_mask, "simulated_wait_mins"], expected_peak, atol=0.1)
    assert np.allclose(sim2.loc[offpeak_mask, "simulated_wait_mins"], sim0.loc[offpeak_mask, "wait_time_mins"])
    assert sim2.loc[peak_mask, "simulated_sla_breach_flag"].mean() < sim0.loc[peak_mask, "simulated_sla_breach_flag"].mean()


def test_sql_views_and_pk_integrity():
    """Confirm unique visit_id grain and non-empty SQL views across 4 staffing scenarios."""
    raw = simulate_er_encounters(n_rows=4_000, seed=99)
    marts = build_er_warehouse(raw)
    fact = marts["fact_er_encounters"]

    assert len(fact) == 4_000
    assert fact["visit_id"].nunique() == 4_000
    assert len(marts["executive_kpis"]) == 12
    assert list(marts["staffing_simulation"]["extra_nurses"]) == [0, 1, 2, 3]
