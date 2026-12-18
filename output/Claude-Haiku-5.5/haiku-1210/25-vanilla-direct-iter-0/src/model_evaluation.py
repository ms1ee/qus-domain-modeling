"""Prediction accuracy, sensitivity, latent-period and isolation studies, and reporting."""

import logging

import numpy as np
import pandas as pd

from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import MODEL_TARGETS, error_metrics

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")
ISOLATION_STRATEGIES = {
    "no isolation": {"v1": 0.0, "v2": 0.0},
    "exposed isolation only": {"v1": 1.0 / 5.0, "v2": 0.0},
    "infectious isolation only": {"v1": 0.0, "v2": 1.0 / 3.0},
    "full isolation (v1 + v2)": {"v1": 1.0 / 5.0, "v2": 1.0 / 3.0},
}


def _pct_change(new, old):
    """Percentage change of new relative to old (0 when old is 0)."""
    if old == 0:
        return 0.0
    return 100.0 * (new - old) / old


def _seir_outcomes(config):
    """Run SEIR and return peak infectious count, peak day and final size."""
    model = SEIRModel(config)
    res = model.run_simulation()
    infectious = res["I"]
    peak_idx = int(np.argmax(infectious))
    return {
        "peak_infectious": float(infectious[peak_idx]),
        "peak_day": peak_idx,
        "final_size": float(model.N - res["S"][-1]),
        "final_recovered": float(res["R"][-1]),
        "R0_basic": float(res["R0_basic"]),
    }


def evaluate_model_predictions(daily_data, fits, output_path):
    """Compare fitted models with observed data (MSE, MAE, RMSE) and write a report."""
    observed = {k: daily_data[k].to_numpy(dtype=float) for k in ("I", "R")}
    rows = []
    for name, res in fits.items():
        if "error" in res:
            continue
        for target in MODEL_TARGETS[name]:
            metrics = error_metrics(observed[target], res["fitted"][target])
            rows.append({"model": name, "target": target, **metrics})
    baseline = np.concatenate(([observed["I"][0]], observed["I"][:-1]))
    rows.append({"model": "Persistence baseline", "target": "I",
                 **error_metrics(observed["I"], baseline)})

    fitted_i = [r for r in rows if r["target"] == "I" and r["model"] != "Persistence baseline"]
    best = min(fitted_i, key=lambda r: r["MSE"]) if fitted_i else None
    lines = ["MODEL COMPARISON: PREDICTION ERROR AGAINST OBSERVED DATA", "=" * 70,
             f"{'Model':<22}{'Target':<8}{'MSE':>16}{'MAE':>16}{'RMSE':>16}"]
    for row in rows:
        lines.append(f"{row['model']:<22}{row['target']:<8}{row['MSE']:>16.6g}"
                     f"{row['MAE']:>16.6g}{row['RMSE']:>16.6g}")
    lines.append("")
    if best is not None:
        lines.append(f"Conclusion: {best['model']} gives the smallest infectious-count MSE "
                     f"({best['MSE']:.4g}) among the fitted models.")
    else:
        lines.append("Conclusion: no fitted model was available for comparison.")
    with open(output_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return {"rows": rows, "best_model": best["model"] if best else None}


def run_sensitivity_analysis(base_config, relative_changes=(0.5, 0.8, 0.9, 1.1, 1.2, 1.5),
                             parameters=SENSITIVITY_PARAMETERS):
    """One-at-a-time sensitivity of SEIR outcomes to relative parameter changes."""
    factors = sorted(set(float(f) for f in relative_changes) | {1.0})
    base_outcomes = _seir_outcomes(base_config)
    rows = []
    for param in parameters:
        base_value = float(base_config[param])
        for factor in factors:
            cfg = dict(base_config)
            cfg[param] = base_value * factor
            outcomes = _seir_outcomes(cfg)
            rows.append({
                "parameter": param,
                "base_value": base_value,
                "relative_change": factor,
                "value": cfg[param],
                **outcomes,
                "peak_change_pct": _pct_change(outcomes["peak_infectious"],
                                               base_outcomes["peak_infectious"]),
                "final_size_change_pct": _pct_change(outcomes["final_size"],
                                                     base_outcomes["final_size"]),
            })
    return rows


def write_sensitivity_csv(rows, path):
    """Write the sensitivity rows to a CSV file."""
    pd.DataFrame(rows).to_csv(path, index=False, float_format="%.6g")
    return str(path)


def _find_row(rows, param, factor):
    for row in rows:
        if row["parameter"] == param and abs(row["relative_change"] - factor) < 1e-9:
            return row
    return None


def write_sensitivity_summary(rows, path):
    """Compute central-difference elasticities (+-10%) and write a summary file."""
    params = list(dict.fromkeys(r["parameter"] for r in rows))
    elasticity_final = {}
    elasticity_peak = {}
    for param in params:
        low = _find_row(rows, param, 0.9)
        high = _find_row(rows, param, 1.1)
        base = _find_row(rows, param, 1.0)
        if low is None or high is None or base is None:
            continue
        if base["final_size"] != 0:
            elasticity_final[param] = ((high["final_size"] - low["final_size"])
                                       / base["final_size"]) / 0.2
        if base["peak_infectious"] != 0:
            elasticity_peak[param] = ((high["peak_infectious"] - low["peak_infectious"])
                                      / base["peak_infectious"]) / 0.2
    most = max(elasticity_final, key=lambda k: abs(elasticity_final[k])) \
        if elasticity_final else None
    lines = ["SENSITIVITY ANALYSIS SUMMARY (SEIR model)", "=" * 70,
             "Elasticity = (relative change in output) / (relative change in parameter),",
             "estimated from +-10% perturbations around the baseline.", "",
             f"{'Parameter':<12}{'Elasticity (final size)':>26}{'Elasticity (peak I)':>24}"]
    for param in params:
        ef = elasticity_final.get(param, float("nan"))
        ep = elasticity_peak.get(param, float("nan"))
        lines.append(f"{param:<12}{ef:>26.4f}{ep:>24.4f}")
    lines.append("")
    if most is not None:
        lines.append(f"Most influential parameter on final epidemic size: {most}")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return {"elasticity_final_size": elasticity_final,
            "elasticity_peak": elasticity_peak, "most_sensitive": most}


def run_latent_period_comparison(base_config, infectivity_levels=(0.0, 0.5, 1.0),
                                 output_path=None):
    """Compare SEIR dynamics without and with infectiousness during incubation."""
    rows = []
    for level in infectivity_levels:
        cfg = dict(base_config)
        cfg["latent_infectivity"] = float(level)
        outcomes = _seir_outcomes(cfg)
        label = ("without incubation-period infectiousness" if level == 0
                 else f"with incubation-period infectiousness (k={level:g})")
        rows.append({"label": label, "latent_infectivity": float(level), **outcomes})
    base = rows[0]
    for row in rows:
        row["peak_change_pct"] = _pct_change(row["peak_infectious"], base["peak_infectious"])
        row["final_size_change_pct"] = _pct_change(row["final_size"], base["final_size"])
    if output_path is not None:
        lines = ["LATENT PERIOD INFECTIOUSNESS COMPARISON (SEIR)", "=" * 70]
        for row in rows:
            lines.append(row["label"])
            lines.append(f"  peak infectious : {row['peak_infectious']:.2f} "
                         f"(day {row['peak_day']}, change {row['peak_change_pct']:+.2f}%)")
            lines.append(f"  final size      : {row['final_size']:.2f} "
                         f"(change {row['final_size_change_pct']:+.2f}%)")
            lines.append(f"  final recovered : {row['final_recovered']:.2f}")
            lines.append("")
        with open(output_path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
    return rows


def _solve_isolation(config):
    model = IsolationSEIRModel(config)
    model.solve_ode()
    return {"time": model.time, "S": model.S, "E": model.E, "I": model.I,
            "Sq": model.Sq, "Eq": model.Eq, "H": model.H, "R": model.R,
            "N": model.N}


def _isolation_metrics(arrays):
    infected_total = arrays["E"] + arrays["I"] + arrays["Eq"] + arrays["H"] + arrays["R"]
    peak_idx = int(np.argmax(arrays["I"]))
    return {
        "peak_infectious": float(arrays["I"][peak_idx]),
        "peak_day": peak_idx,
        "final_infected": float(infected_total[-1]),
        "final_hospitalised": float(arrays["H"][-1]),
    }


def run_isolation_comparison(base_config):
    """Simulate the isolation model with q = 0 (before) and with base q (after)."""
    before_cfg = dict(base_config)
    before_cfg["q"] = 0.0
    before = _solve_isolation(before_cfg)
    after = _solve_isolation(dict(base_config))
    metrics = {"without isolation": _isolation_metrics(before),
               "with isolation": _isolation_metrics(after)}
    b_m, a_m = metrics["without isolation"], metrics["with isolation"]
    return {
        "before": before,
        "after": after,
        "metrics": metrics,
        "peak_reduction_pct": -_pct_change(a_m["peak_infectious"], b_m["peak_infectious"]),
        "final_infected_reduction_pct": -_pct_change(a_m["final_infected"],
                                                     b_m["final_infected"]),
    }


def run_spatial_isolation_analysis(base_config):
    """Run the spatial model for each isolation strategy and summarise the effect."""
    rows = []
    results = {}
    population = int(base_config.get("num_individuals", 2500))
    for label, overrides in ISOLATION_STRATEGIES.items():
        cfg = dict(base_config)
        cfg.update(overrides)
        model = SpatialBrownianModel(cfg)
        res = model.run_simulation()
        peak_idx = int(np.argmax(res["I"]))
        final_size = float(population - res["S"][-1])
        rows.append({"strategy": label, "v1": overrides["v1"], "v2": overrides["v2"],
                     "peak_infectious": float(res["I"][peak_idx]), "peak_day": peak_idx,
                     "final_size": final_size,
                     "max_isolated": float(np.max(res["isolated"]))})
        results[label] = {"result": res, "model": model}
    base_row = rows[0]
    for row in rows:
        row["final_size_reduction_pct"] = -_pct_change(row["final_size"],
                                                       base_row["final_size"])
        row["peak_reduction_pct"] = -_pct_change(row["peak_infectious"],
                                                 base_row["peak_infectious"])
    return rows, results


def write_seir_summary(result, config, path):
    """Write a short text summary of the SEIR run."""
    infectious = result["I"]
    peak_idx = int(np.argmax(infectious))
    lines = ["SEIR MODEL SUMMARY", "=" * 50,
             f"N = {config['N']}, beta = {config['beta']}, sigma = {config['sigma']}, "
             f"gamma = {config['gamma']}, r = {config['r']}",
             f"days = {config['days']}, dt = {config['dt']}",
             f"Basic reproduction number R0 = beta*r/gamma = {result['R0_basic']:.4f}",
             f"Peak infectious: {infectious[peak_idx]:.2f} on day {peak_idx}",
             f"Final susceptible: {result['S'][-1]:.2f}",
             f"Final recovered: {result['R'][-1]:.2f}",
             f"Total ever infected (N - S_end): {config['N'] - result['S'][-1]:.2f}"]
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return str(path)


def _fmt(value, spec=".4g"):
    if value is None:
        return "n/a"
    if isinstance(value, float) and np.isnan(value):
        return "n/a"
    try:
        return format(value, spec)
    except (TypeError, ValueError):
        return str(value)


def write_analysis_summary(path, summary):
    """Write the consolidated analysis report (reports/analysis_summary.txt)."""
    lines = ["ANALYSIS SUMMARY", "=" * 70, ""]
    add = lines.append

    add("1. MODEL FIT ASSESSMENT")
    add("-" * 70)
    if "si" in summary:
        si = summary["si"]
        add(f"SI   : peak I = {_fmt(si.get('peak_I'), '.1f')} on day {si.get('peak_day')}, "
            f"final I = {_fmt(si.get('final_I'), '.1f')}")
    if "sir" in summary:
        sir = summary["sir"]
        add(f"SIR  : R0 = beta/gamma = {_fmt(sir.get('R0'))}, peak I = "
            f"{_fmt(sir.get('peak_I'), '.1f')} on day {sir.get('peak_day')}, "
            f"final R = {_fmt(sir.get('final_R'), '.1f')}")
        for issue in sir.get("issues", []):
            add(f"       consistency issue: {issue}")
    if "seir" in summary:
        seir = summary["seir"]
        add(f"SEIR : R0 = beta*r/gamma = {_fmt(seir.get('R0_basic'))}, peak I = "
            f"{_fmt(seir.get('peak_I'), '.1f')} on day {seir.get('peak_day')}, "
            f"final size = {_fmt(seir.get('final_size'), '.1f')}")
    for label, message in summary.get("sir_edge_cases", []):
        add(f"Edge case [{label}]: {message}")
    add("")

    add("2. PARAMETER ESTIMATION RESULTS")
    add("-" * 70)
    data = summary.get("data")
    if not data or not data.get("loaded"):
        add("Real data not available; parameter estimation was not performed.")
    else:
        add(f"Source: {data.get('path')}; column mapping accuracy "
            f"{_fmt(data.get('mapping_accuracy', 0) * 100, '.0f')}%")
        for name, res in summary.get("fits", {}).items():
            if "error" in res:
                add(f"{name}: failed ({res['error']})")
                continue
            params = ", ".join(f"{k}={v:.5f}" for k, v in res["parameters"].items())
            add(f"{name}: {params}; R0 = {_fmt(res.get('R0'))}")
    add("")

    add("3. PREDICTION ACCURACY ANALYSIS")
    add("-" * 70)
    comparison = summary.get("comparison")
    if comparison:
        for row in comparison["rows"]:
            add(f"{row['model']:<22} {row['target']:<3} MSE={row['MSE']:.5g} "
                f"MAE={row['MAE']:.5g}")
        add(f"Best model (infectious count): {comparison.get('best_model')}")
    else:
        add("Not available.")
    add("")

    add("4. SENSITIVITY ANALYSIS")
    add("-" * 70)
    sens = summary.get("sensitivity")
    if sens:
        for param, value in sens["elasticity_final_size"].items():
            add(f"elasticity of final size w.r.t. {param}: {value:.4f}")
        add(f"Most influential parameter: {sens.get('most_sensitive')}")
    else:
        add("Not available.")
    add("")

    add("5. LATENT PERIOD INFECTIOUSNESS")
    add("-" * 70)
    for row in summary.get("latent", []):
        add(f"{row['label']}: peak I = {row['peak_infectious']:.1f}, "
            f"final size = {row['final_size']:.1f} ({row['final_size_change_pct']:+.2f}%)")
    if not summary.get("latent"):
        add("Not available.")
    add("")

    add("6. ISOLATION MEASURES")
    add("-" * 70)
    iso = summary.get("isolation")
    if iso:
        add(f"Peak infectious reduction with isolation: {iso['peak_reduction_pct']:.2f}%")
        add(f"Final infected reduction with isolation: "
            f"{iso['final_infected_reduction_pct']:.2f}%")
    else:
        add("Not available.")
    add("")

    add("7. SPATIAL BROWNIAN TRANSMISSION")
    add("-" * 70)
    for row in summary.get("spatial", []):
        add(f"{row['strategy']:<28} peak I={row['peak_infectious']:.0f} "
            f"final size={row['final_size']:.0f} "
            f"(final size change {-row['final_size_reduction_pct']:+.1f}%)")
    if not summary.get("spatial"):
        add("Not available.")
    add("")

    add("8. MODEL COMPARISON CONCLUSIONS")
    add("-" * 70)
    add("Models with an incubation (E) compartment capture the delay between exposure and")
    add("infectiousness; isolation and spatial strategies reduce peak and final sizes.")
    errors = summary.get("errors", [])
    if errors:
        add("")
        add("Pipeline issues encountered:")
        for err in errors:
            add(f"  - {err}")

    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return str(path)
