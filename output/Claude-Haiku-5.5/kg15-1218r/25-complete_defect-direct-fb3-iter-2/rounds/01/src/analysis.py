"""Analysis studies: parameter sensitivity, latent-period infectiousness,
isolation comparison and spatial isolation strategies."""

import numpy as np
import pandas as pd

from models.common import merge_config
from models.isolation_seir_model import DEFAULT_CONFIG as ISOLATION_DEFAULT
from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULT
from models.seir_model import SEIRModel
from models.sir_model import DEFAULT_CONFIG as SIR_DEFAULT
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel

SENSITIVITY_FACTORS = (0.5, 0.8, 1.0, 1.2, 1.5)
LATENT_INFECTIVITIES = (0.0, 0.5, 1.0)
DEFAULT_SPATIAL_STRATEGY = "combined_isolation"
SPATIAL_STRATEGIES = {
    "no_isolation": {"v1": 0.0, "v2": 0.0},
    "exposed_isolation": {"v1": 1.0 / 5.0, "v2": 0.0},
    "infectious_isolation": {"v1": 0.0, "v2": 1.0 / 3.0},
    DEFAULT_SPATIAL_STRATEGY: {"v1": 1.0 / 5.0, "v2": 1.0 / 3.0},
}


def epidemic_metrics(time, infected, removed):
    """Peak infected count, day of the peak and final removed count."""
    time = np.asarray(time, dtype=float)
    infected = np.asarray(infected, dtype=float)
    removed = np.asarray(removed, dtype=float)
    peak = int(np.argmax(infected))
    return {"peak_I": float(infected[peak]), "peak_day": float(time[peak]),
            "final_R": float(removed[-1])}


# ---------------------------------------------------------------- sensitivity
def sensitivity_analysis(factors=SENSITIVITY_FACTORS, sir_config=None, seir_config=None):
    """Scale each key parameter by the given factors and record epidemic metrics.

    Returns:
        list of dict rows (model, parameter, factor, value, R0, peak_I, peak_day, final_R).
    """
    rows = []
    sir_base = merge_config(SIR_DEFAULT, sir_config)
    for parameter in ("beta", "gamma"):
        for factor in factors:
            cfg = dict(sir_base)
            cfg[parameter] = sir_base[parameter] * factor
            out = SIRModel(cfg).run_simulation()
            metrics = epidemic_metrics(out["time"], out["I"], out["R"])
            rows.append({"model": "SIR", "parameter": parameter, "factor": factor,
                         "value": cfg[parameter], "R0": cfg["beta"] / cfg["gamma"],
                         **metrics})

    seir_base = merge_config(SEIR_DEFAULT, seir_config)
    for parameter in ("beta", "sigma", "gamma"):
        for factor in factors:
            cfg = dict(seir_base)
            cfg[parameter] = seir_base[parameter] * factor
            out = SEIRModel(cfg).run_simulation()
            metrics = epidemic_metrics(out["time"], out["I"], out["R"])
            rows.append({"model": "SEIR", "parameter": parameter, "factor": factor,
                         "value": cfg[parameter], "R0": cfg["beta"] / cfg["gamma"],
                         **metrics})
    return rows


def save_sensitivity_csv(rows, path):
    """Write the sensitivity rows to a CSV file."""
    pd.DataFrame(rows).to_csv(path, index=False, float_format="%.6g")


def _elasticity(low, high, base):
    """Central-difference elasticity between factors 0.8 and 1.2."""
    if base == 0:
        return float("nan")
    return ((high - low) / base) / (1.2 - 0.8)


def summarize_sensitivity(rows):
    """Elasticities of peak infection and final size for every parameter."""
    groups = {}
    for row in rows:
        groups.setdefault((row["model"], row["parameter"]), {})[round(row["factor"], 6)] = row
    entries = []
    for (model, parameter), by_factor in groups.items():
        base, low, high = by_factor.get(1.0), by_factor.get(0.8), by_factor.get(1.2)
        if base is None or low is None or high is None:
            continue
        entries.append((model, parameter,
                        _elasticity(low["peak_I"], high["peak_I"], base["peak_I"]),
                        _elasticity(low["final_R"], high["final_R"], base["final_R"])))
    entries.sort(key=lambda e: abs(e[2]) if not np.isnan(e[2]) else 0.0, reverse=True)

    lines = ["Sensitivity analysis summary",
             "Elasticity = relative change of output / relative change of parameter,",
             "estimated from parameter values scaled by 0.8 and 1.2.", "",
             f"{'model':<6}{'parameter':<11}{'elasticity(peak_I)':>20}{'elasticity(final_R)':>22}"]
    for model, parameter, e_peak, e_final in entries:
        lines.append(f"{model:<6}{parameter:<11}{e_peak:>20.4f}{e_final:>22.4f}")
    if entries:
        top = entries[0]
        lines.append("")
        lines.append(f"Most influential parameter on peak infection: {top[0]} {top[1]} "
                     f"(elasticity {top[2]:.3f}).")
    return lines


# ------------------------------------------------------------- latent period
def latent_period_comparison(seir_config=None, infectivities=LATENT_INFECTIVITIES):
    """Compare SEIR outcomes for different infectiousness of exposed individuals.

    Returns:
        list of dict rows, one per infectivity value (first row is the baseline).
    """
    base = merge_config(SEIR_DEFAULT, seir_config)
    rows = []
    for eps in infectivities:
        out = SEIRModel(dict(base, E_infectivity=eps)).run_simulation()
        metrics = epidemic_metrics(out["time"], out["I"], out["R"])
        rows.append({"E_infectivity": eps, **metrics,
                     "total_infected": float(base["N"]) - float(out["S"][-1]),
                     "R0": out["R0_basic"]})
    return rows


def format_latent_comparison(rows):
    """Return the lines of the latent-period comparison report."""
    lines = ["Latent-period infectiousness comparison",
             "E_infectivity = relative infectiousness of exposed individuals "
             "(0 = not infectious, 1 = as infectious as I).", "",
             f"{'E_infectivity':>14}{'peak_I':>12}{'peak_day':>10}{'final_R':>12}"
             f"{'total_infected':>16}{'R0':>8}"]
    for row in rows:
        lines.append(f"{row['E_infectivity']:>14.2f}{row['peak_I']:>12.1f}{row['peak_day']:>10.1f}"
                     f"{row['final_R']:>12.1f}{row['total_infected']:>16.1f}{row['R0']:>8.3f}")
    if len(rows) > 1:
        base = rows[0]
        lines.append("")
        for row in rows[1:]:
            change = 100.0 * (row["peak_I"] - base["peak_I"]) / base["peak_I"] if base["peak_I"] else float("nan")
            lines.append(f"E_infectivity={row['E_infectivity']:.2f}: peak infected changes by "
                         f"{change:+.2f}% relative to the non-infectious latent period.")
    return lines


# ----------------------------------------------------------------- isolation
def _isolation_states(model):
    states = {name: getattr(model, name) for name in ("S", "E", "I", "Sq", "Eq", "H", "R")}
    states["time"] = model.time
    return states


def _isolation_metrics(states, population):
    infected = states["I"]
    peak = int(np.argmax(infected))
    total = population - states["S"][-1] - states["Sq"][-1]
    return {"peak_I": float(infected[peak]), "peak_day": float(states["time"][peak]),
            "peak_H": float(np.max(states["H"])), "final_R": float(states["R"][-1]),
            "total_infected": float(total)}


def isolation_comparison(config=None):
    """Run the isolation SEIR model with and without isolation measures.

    The baseline sets q = 0 (susceptible isolation) and alpha = 0 (exposed
    isolation); all other parameters are identical.

    Returns:
        dict with "baseline" and "isolated" state dicts (arrays and "time"),
        and "metrics" with per-scenario metrics and the reduction in total
        infections (percent).
    """
    base = merge_config(ISOLATION_DEFAULT, config)
    no_isolation = dict(base, q=0.0, alpha=0.0)

    baseline_model = IsolationSEIRModel(no_isolation)
    baseline_model.solve_ode()
    isolated_model = IsolationSEIRModel(base)
    isolated_model.solve_ode()

    baseline = _isolation_states(baseline_model)
    isolated = _isolation_states(isolated_model)
    metrics_base = _isolation_metrics(baseline, baseline_model.N)
    metrics_iso = _isolation_metrics(isolated, isolated_model.N)
    if metrics_base["total_infected"] > 0:
        reduction = 100.0 * (metrics_base["total_infected"] - metrics_iso["total_infected"]) \
            / metrics_base["total_infected"]
    else:
        reduction = float("nan")
    return {"baseline": baseline, "isolated": isolated,
            "metrics": {"baseline": metrics_base, "isolated": metrics_iso,
                        "total_infection_reduction_pct": reduction}}


def format_isolation(result):
    """Return the lines describing the isolation comparison."""
    base = result["metrics"]["baseline"]
    iso = result["metrics"]["isolated"]
    lines = ["Isolation measures comparison (seven-state model, 70 days)", ""]
    for label, m in (("Without isolation", base), ("With isolation", iso)):
        lines.append(f"{label}: peak I = {m['peak_I']:.1f} on day {m['peak_day']:.0f}, "
                     f"peak H = {m['peak_H']:.1f}, total infected = {m['total_infected']:.1f}, "
                     f"final R = {m['final_R']:.1f}")
    lines.append("")
    lines.append(f"Reduction in total infections due to isolation: "
                 f"{result['metrics']['total_infection_reduction_pct']:.2f}%")
    return lines


# ------------------------------------------------------------------- spatial
def run_spatial_strategies(spatial_config=None, seed=42, frame_callback=None,
                           frame_strategy=DEFAULT_SPATIAL_STRATEGY):
    """Run the spatial model under each isolation strategy with the same seed.

    Args:
        spatial_config: user overrides for the spatial model.
        seed: random seed shared by all strategies.
        frame_callback: optional ``callback(time, model)`` used for the
            strategy named ``frame_strategy``.

    Returns:
        dict mapping strategy name to the run_simulation() result dict.
    """
    results = {}
    base = dict(spatial_config or {})
    for name, overrides in SPATIAL_STRATEGIES.items():
        settings = dict(base)
        settings.update(overrides)
        settings.setdefault("seed", seed)
        model = SpatialBrownianModel(settings)
        callback = frame_callback if name == frame_strategy else None
        results[name] = model.run_simulation(callback=callback)
    return results


def summarize_spatial(results):
    """Peak infection, total infections and isolation usage per strategy."""
    summary = {}
    for name, res in results.items():
        population = float(res["S"][0] + res["E"][0] + res["I"][0] + res["R"][0])
        metrics = epidemic_metrics(res["time"], res["I"], res["R"])
        summary[name] = {**metrics,
                         "total_infected": population - float(res["S"][-1]),
                         "peak_isolated": float(np.max(res["isolated"]))}
    return summary


def format_spatial(summary):
    """Return the lines describing the spatial isolation strategies."""
    lines = ["Spatial Brownian model: inhibition effect of isolation strategies", "",
             f"{'strategy':<24}{'peak_I':>10}{'peak_day':>10}{'total_infected':>16}"
             f"{'peak_isolated':>15}"]
    for name, m in summary.items():
        lines.append(f"{name:<24}{m['peak_I']:>10.1f}{m['peak_day']:>10.1f}"
                     f"{m['total_infected']:>16.1f}{m['peak_isolated']:>15.1f}")
    if "no_isolation" in summary and DEFAULT_SPATIAL_STRATEGY in summary:
        base = summary["no_isolation"]["total_infected"]
        comb = summary[DEFAULT_SPATIAL_STRATEGY]["total_infected"]
        if base > 0:
            lines.append("")
            lines.append(f"Combined isolation reduces total infections by "
                         f"{100.0 * (base - comb) / base:.2f}% relative to no isolation.")
    return lines
