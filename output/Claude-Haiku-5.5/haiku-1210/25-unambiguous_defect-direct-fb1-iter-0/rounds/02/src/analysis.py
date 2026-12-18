"""Scenario and sensitivity analyses built on the model implementations."""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from models.common import merge_config
from models.isolation_seir_model import DEFAULT_CONFIG as ISOLATION_DEFAULTS
from models.isolation_seir_model import IsolationSEIRModel, STATE_NAMES
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.seir_model import SEIRModel
from models.spatial_brownian_model import DEFAULT_CONFIG as SPATIAL_DEFAULTS
from models.spatial_brownian_model import SpatialBrownianModel
from reporting import format_table
from validation import check_number

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")
SENSITIVITY_LOW = 0.8
SENSITIVITY_HIGH = 1.2
LATENT_EPSILONS = (0.0, 0.5, 1.0)
SPATIAL_ISOLATION_SCENARIOS = {
    "no_isolation": (0.0, 0.0),
    "exposed_isolation_only": (1.0 / 5.0, 0.0),
    "infectious_isolation_only": (0.0, 1.0 / 3.0),
    "full_isolation": (1.0 / 5.0, 1.0 / 3.0),
}


def _pct_change(new, old):
    if old == 0:
        return float("nan")
    return 100.0 * (new - old) / old


def epidemic_metrics(result, population):
    """Peak infectious count and day, final epidemic size and total infections.

    ``result`` must contain arrays "I", "R" and "S".
    """
    infectious = np.asarray(result["I"], dtype=float)
    peak_day = int(np.argmax(infectious))
    return {
        "peak_I": float(infectious[peak_day]),
        "peak_day": peak_day,
        "final_size": float(result["R"][-1]),
        "total_infections": float(population - result["S"][-1]),
    }


def run_sensitivity_analysis(base_config=None, low=SENSITIVITY_LOW,
                             high=SENSITIVITY_HIGH,
                             parameters=SENSITIVITY_PARAMETERS):
    """One-at-a-time sensitivity of the SEIR model.

    Each parameter is set to ``low``, baseline, and ``high`` times its
    baseline value. Returns a list of row dicts.
    """
    if not (0.0 < low < 1.0 < high):
        raise ValueError("sensitivity factors must satisfy 0 < low < 1 < high")
    base = merge_config(SEIR_DEFAULTS, base_config)
    population = check_number("N", base["N"], minimum=0, strict_min=True)
    base_metrics = epidemic_metrics(SEIRModel(base).run_simulation(),
                                    population)
    rows = []
    for name in parameters:
        if name not in base or base[name] is None:
            raise ValueError(f"unknown or unset sensitivity parameter {name!r}")
        for factor in (low, 1.0, high):
            cfg = dict(base)
            cfg[name] = float(base[name]) * factor
            result = SEIRModel(cfg).run_simulation()
            metrics = epidemic_metrics(result, population)
            rows.append({
                "parameter": name,
                "factor": factor,
                "value": cfg[name],
                **metrics,
                "peak_I_change_pct": _pct_change(metrics["peak_I"],
                                                 base_metrics["peak_I"]),
                "final_size_change_pct": _pct_change(
                    metrics["final_size"], base_metrics["final_size"]),
            })
    return rows


def write_sensitivity_csv(rows, path):
    """Write the sensitivity rows to a CSV file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(path, index=False, float_format="%.6g")
    logger.info("wrote sensitivity data to %s", path)
    return path


def summarize_sensitivity(rows, low=SENSITIVITY_LOW, high=SENSITIVITY_HIGH):
    """Elasticities of peak and final size; returns report lines."""
    by_param = {}
    for row in rows:
        by_param.setdefault(row["parameter"], {})[row["factor"]] = row
    span = high - low
    table, ranking = [], []
    for name, group in by_param.items():
        base, lo, hi = group[1.0], group[low], group[high]

        def elasticity(key, base=base, lo=lo, hi=hi):
            if base[key] == 0:
                return float("nan")
            return ((hi[key] - lo[key]) / base[key]) / span

        e_peak = elasticity("peak_I")
        e_final = elasticity("final_size")
        table.append({"parameter": name, "elasticity_peak_I": e_peak,
                      "elasticity_final_size": e_final})
        score = abs(e_final) if np.isfinite(e_final) else 0.0
        ranking.append((score, name))
    lines = [
        "Sensitivity analysis summary (SEIR, one-at-a-time)",
        f"Perturbation factors: {low} and {high} of the baseline value",
        "Elasticity = relative change of output / relative change of input",
        "",
    ]
    if table:
        lines.extend(format_table(table, ["parameter", "elasticity_peak_I",
                                          "elasticity_final_size"]))
        ranking.sort(reverse=True)
        lines.append("")
        lines.append("Most influential parameter on final size: "
                     f"{ranking[0][1]}")
    else:
        lines.append("No sensitivity rows were produced.")
    return lines


def run_latent_period_comparison(base_config=None,
                                 epsilons=LATENT_EPSILONS):
    """Compare SEIR runs with different infectiousness during incubation."""
    base = merge_config(SEIR_DEFAULTS, base_config)
    rows = []
    for eps in epsilons:
        cfg = dict(base)
        cfg["exposed_infectiousness"] = float(eps)
        model = SEIRModel(cfg)
        result = model.run_simulation()
        label = ("no latent infectiousness" if eps == 0
                 else f"latent infectiousness eps={eps:g}")
        rows.append({
            "scenario": label,
            "exposed_infectiousness": float(eps),
            "R0_basic": result["R0_basic"],
            **epidemic_metrics(result, model.N),
        })
    return rows


def summarize_latent(rows, days):
    """Report lines comparing the latent-period scenarios."""
    lines = [
        "Latent-period infectiousness comparison (SEIR model)",
        f"Simulation length: {days} days",
        "exposed_infectiousness = relative infectiousness of exposed people",
        "",
    ]
    columns = ["scenario", "exposed_infectiousness", "R0_basic", "peak_I",
               "peak_day", "final_size", "total_infections"]
    lines.extend(format_table(rows, columns))
    if len(rows) >= 2:
        base = rows[0]
        for row in rows[1:]:
            lines.append(
                f"{row['scenario']}: peak infectious changes by "
                f"{_pct_change(row['peak_I'], base['peak_I']):+.1f}% and final "
                f"size by {_pct_change(row['final_size'], base['final_size']):+.1f}%"
                " relative to no latent infectiousness")
    return lines


def run_isolation_comparison(config=None):
    """Run the isolation model with and without isolation (q = 0).

    Returns (baseline, isolated), each a dict of state arrays and "time".
    """
    cfg = merge_config(ISOLATION_DEFAULTS, config)
    isolated = IsolationSEIRModel(cfg)
    isolated.solve_ode()
    no_isolation_cfg = dict(cfg)
    no_isolation_cfg["q"] = 0.0
    baseline = IsolationSEIRModel(no_isolation_cfg)
    baseline.solve_ode()
    return _state_arrays(baseline), _state_arrays(isolated)


def _state_arrays(model):
    arrays = {name: np.asarray(getattr(model, name), dtype=float)
              for name in STATE_NAMES}
    arrays["time"] = np.asarray(model.time, dtype=float)
    return arrays


def summarize_isolation(baseline, isolated, population):
    """Report lines comparing peak and total infections with/without isolation."""
    def stats(arrays):
        peak_day = int(np.argmax(arrays["I"]))
        return {
            "peak_I": float(arrays["I"][peak_day]),
            "peak_day": peak_day,
            "peak_H": float(np.max(arrays["H"])),
            "final_R": float(arrays["R"][-1]),
            "total_infections": float(population - arrays["S"][-1]
                                      - arrays["Sq"][-1]),
        }

    base_stats = stats(baseline)
    iso_stats = stats(isolated)
    rows = [{"scenario": "without isolation", **base_stats},
            {"scenario": "with isolation", **iso_stats}]
    lines = ["Isolation comparison (seven-state model)", ""]
    lines.extend(format_table(rows, ["scenario", "peak_I", "peak_day",
                                     "peak_H", "final_R",
                                     "total_infections"]))
    reduction = _pct_change(iso_stats["total_infections"],
                            base_stats["total_infections"])
    lines.append("")
    lines.append(f"Change in total infections with isolation: {reduction:+.1f}%")
    lines.append(f"Change in peak infectious count: "
                 f"{_pct_change(iso_stats['peak_I'], base_stats['peak_I']):+.1f}%")
    return lines


def run_spatial_isolation_scenarios(base_config=None):
    """Run the spatial model under several isolation strategies."""
    base = merge_config(SPATIAL_DEFAULTS, base_config)
    rows = []
    for name, (v1, v2) in SPATIAL_ISOLATION_SCENARIOS.items():
        cfg = dict(base)
        cfg["v1"] = v1
        cfg["v2"] = v2
        result = SpatialBrownianModel(cfg).run_simulation(
            record_snapshots=False)
        peak_day = int(np.argmax(result["I"]))
        rows.append({
            "scenario": name,
            "v1": v1,
            "v2": v2,
            "peak_I": float(result["I"][peak_day]),
            "peak_day": peak_day,
            "final_R": float(result["R"][-1]),
            "total_infected": float(result["total_infected"]),
            "mean_isolated": float(np.mean(result["isolated"])),
        })
    return rows


def summarize_spatial(rows):
    """Report lines for the spatial isolation strategy comparison."""
    lines = ["Spatial Brownian model: isolation strategy comparison", ""]
    lines.extend(format_table(rows, ["scenario", "v1", "v2", "peak_I",
                                     "peak_day", "final_R", "total_infected",
                                     "mean_isolated"]))
    base = next((r for r in rows if r["scenario"] == "no_isolation"), None)
    if base is not None and base["total_infected"] > 0:
        lines.append("")
        for row in rows:
            reduction = 100.0 * (1.0 - row["total_infected"]
                                 / base["total_infected"])
            lines.append(f"{row['scenario']}: total infections reduced by "
                         f"{reduction:.1f}% relative to no isolation")
    return lines
