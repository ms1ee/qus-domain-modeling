"""Scenario runs for the spatial Brownian model: isolation strategies and replicates."""

from __future__ import annotations

import numpy as np

from config import DEFAULT_SPATIAL_CONFIG, merge_config
from models.spatial_brownian_model import SpatialBrownianModel

SERIES_KEYS = ("time", "S", "E", "I", "R", "isolated")

SCENARIOS = {
    "no_isolation": {"isolation_enabled": False},
    "exposed_isolation_only": {"v2": 0.0},
    "infectious_isolation_only": {"v1": 0.0},
    "full_isolation_14d": {},
    "full_isolation_7d": {"isolation_duration": 7},
}


def summarize_spatial_series(series: dict) -> dict:
    """Summary metrics for a spatial run (peak, final attack rate, isolation peak)."""
    infected = np.asarray(series["I"], dtype=float)
    peak = int(np.argmax(infected))
    total = float(series["S"][0] + series["E"][0] + series["I"][0] + series["R"][0])
    ever_infected = float(series["E"][-1] + series["I"][-1] + series["R"][-1])
    return {
        "peak_infected": float(infected[peak]),
        "peak_day": float(series["time"][peak]),
        "final_removed": float(series["R"][-1]),
        "final_attack_rate": ever_infected / total if total > 0 else float("nan"),
        "peak_isolated": float(np.max(series["isolated"])),
    }


def run_primary_spatial(config: dict | None = None):
    """Run one spatial simulation with full position history recorded for animation.

    Returns
    -------
    tuple
        (model, series) where series is the dictionary returned by run_simulation.
    """
    model = SpatialBrownianModel(config)
    series = model.run_simulation(record_history=True)
    return model, series


def run_isolation_scenarios(base_config: dict | None = None, replicates: int | None = None,
                            scenarios: dict | None = None) -> dict:
    """Run each isolation strategy over several seeded replicates and average the results.

    Returns
    -------
    dict
        Scenario name -> {"series": averaged arrays, "summary": metrics, "overrides": dict}.
    """
    base = merge_config(DEFAULT_SPATIAL_CONFIG, base_config)
    replicates = int(replicates if replicates is not None else base["replicates"])
    if replicates < 1:
        raise ValueError("replicates must be at least 1")
    scenarios = SCENARIOS if scenarios is None else scenarios
    base_seed = 0 if base["seed"] is None else int(base["seed"])

    results = {}
    for name, overrides in scenarios.items():
        runs = []
        for replicate in range(replicates):
            cfg = merge_config(base, overrides)
            cfg["seed"] = base_seed + replicate
            runs.append(SpatialBrownianModel(cfg).run_simulation())
        averaged = {key: np.mean([run[key] for run in runs], axis=0) for key in SERIES_KEYS}
        averaged["time"] = runs[0]["time"]
        results[name] = {
            "series": averaged,
            "summary": summarize_spatial_series(averaged),
            "overrides": dict(overrides),
        }
    return results
