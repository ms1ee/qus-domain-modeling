"""Model evaluation: prediction errors, sensitivity, latent period and isolation studies."""

import logging
from dataclasses import dataclass

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import MODEL_SPECS, simulate_model
from report import write_text_lines

logger = logging.getLogger(__name__)


@dataclass
class PredictionError:
    """Error metrics of one model against observed active infections."""

    model_name: str
    mse: float
    mae: float
    holdout_mse: float
    holdout_mae: float


def prediction_errors(observed, predicted):
    """Return (MSE, MAE) between observed and predicted arrays."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted series must have the same length")
    diff = pred - obs
    return float(np.mean(diff ** 2)), float(np.mean(np.abs(diff)))


def compare_models(estimates, observed, population, holdout_days, fixed_params):
    """Compare fitted models on the full series and on the final holdout window.

    Args:
        estimates: dict model name -> EstimationResult (fitted on the training part).
        observed: dict of full-length arrays with keys "E", "I", "R".
        population: total population N.
        holdout_days: number of final days not used for fitting.
        fixed_params: dict model name -> fixed parameter dict.

    Returns:
        (list of PredictionError, conclusion string)
    """
    n = len(observed["I"])
    init = {"I": float(observed["I"][0]), "R": float(observed["R"][0]),
            "E": float(observed["E"][0])}
    holdout = min(max(int(holdout_days), 1), n - 1)
    errors = []
    for name, estimate in estimates.items():
        spec = MODEL_SPECS[name]
        theta = np.array([estimate.fitted_parameters[p] for p in spec["params"]], dtype=float)
        sim = simulate_model(name, theta, population, init, n - 1, fixed_params.get(name))
        mse, mae = prediction_errors(observed["I"], sim["I"])
        hmse, hmae = prediction_errors(observed["I"][-holdout:], sim["I"][-holdout:])
        errors.append(PredictionError(name, mse, mae, hmse, hmae))
    if not errors:
        raise ValueError("no fitted models available for comparison")
    best_full = min(errors, key=lambda e: e.mse)
    best_hold = min(errors, key=lambda e: e.holdout_mse)
    conclusion = (f"Best fit over the full series: {best_full.model_name} "
                  f"(MSE={best_full.mse:.4g}, MAE={best_full.mae:.4g}). "
                  f"Best {holdout}-day holdout prediction: {best_hold.model_name} "
                  f"(MSE={best_hold.holdout_mse:.4g}, MAE={best_hold.holdout_mae:.4g}).")
    return errors, conclusion


def write_model_comparison(path, errors, conclusion):
    """Write output/results/model_comparison.txt."""
    lines = ["MODEL COMPARISON (prediction error on active infectious cases I)", ""]
    lines.append(f"{'Model':<8}{'MSE':>16}{'MAE':>16}{'Holdout MSE':>16}{'Holdout MAE':>16}")
    for error in errors:
        lines.append(f"{error.model_name:<8}{error.mse:>16.6g}{error.mae:>16.6g}"
                     f"{error.holdout_mse:>16.6g}{error.holdout_mae:>16.6g}")
    lines += ["", "Conclusion: " + conclusion]
    return write_text_lines(path, lines)


def run_seir_scenario(config):
    """Run an SEIR scenario and return summary metrics."""
    result = SEIRModel(config).run_simulation()
    infected = result["I"]
    peak_index = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[peak_index]),
        "peak_day": peak_index,
        "final_size": float(result["R"][-1]),
        "basic_reproduction_number": float(result["R0_basic"]),
    }


def _pct_change(new, old):
    """Percentage change from old to new (0 when old is 0)."""
    if old == 0:
        return 0.0
    return (new - old) / old * 100.0


def sensitivity_analysis(base_config, variations, parameters):
    """Vary each parameter by the given relative amounts and record SEIR outputs.

    Returns:
        pandas.DataFrame with one row per (parameter, variation).
    """
    base = run_seir_scenario(base_config)
    rows = []
    for name in parameters:
        if name not in base_config or base_config[name] is None:
            logger.warning("sensitivity parameter '%s' not in configuration; skipped", name)
            continue
        for variation in variations:
            cfg = dict(base_config)
            cfg[name] = float(base_config[name]) * (1.0 + variation)
            scenario = run_seir_scenario(cfg)
            rows.append({
                "parameter": name,
                "variation_pct": round(variation * 100.0, 6),
                "parameter_value": cfg[name],
                "peak_infected": scenario["peak_infected"],
                "peak_day": scenario["peak_day"],
                "final_size": scenario["final_size"],
                "basic_reproduction_number": scenario["basic_reproduction_number"],
                "peak_change_pct": _pct_change(scenario["peak_infected"], base["peak_infected"]),
                "final_size_change_pct": _pct_change(scenario["final_size"], base["final_size"]),
            })
    return pd.DataFrame(rows)


def sensitivity_summary(frame):
    """Build summary lines: elasticities of the peak and final size (+10% variation)."""
    lines = ["SENSITIVITY ANALYSIS SUMMARY",
             "Elasticity = percentage change of output / percentage change of parameter",
             "(computed from the +10% variation when available).", ""]
    best_name, best_value = None, -1.0
    for name in frame["parameter"].unique():
        subset = frame[frame["parameter"] == name]
        target = subset[np.isclose(subset["variation_pct"], 10.0)]
        if target.empty:
            target = subset.iloc[[-1]]
        row = target.iloc[0]
        variation = float(row["variation_pct"])
        peak_elasticity = float(row["peak_change_pct"]) / variation if variation else 0.0
        final_elasticity = float(row["final_size_change_pct"]) / variation if variation else 0.0
        lines.append(f"{name}: peak elasticity = {peak_elasticity:.4f}, "
                     f"final-size elasticity = {final_elasticity:.4f}")
        if abs(peak_elasticity) > best_value:
            best_name, best_value = name, abs(peak_elasticity)
    if best_name is not None:
        lines += ["", f"Most influential parameter on the infection peak: {best_name}"]
    return lines


def write_sensitivity_outputs(csv_path, summary_path, frame):
    """Write the sensitivity CSV and summary text files."""
    frame.to_csv(csv_path, index=False, float_format="%.6g")
    return write_text_lines(summary_path, sensitivity_summary(frame))


def latent_period_comparison(base_config, latent_infectiousness):
    """Compare SEIR outcomes without and with infectiousness during incubation."""
    variants = [("without_latent_infectiousness", 0.0),
                ("with_latent_infectiousness", float(latent_infectiousness))]
    rows = []
    for label, value in variants:
        cfg = dict(base_config)
        cfg["latent_infectiousness"] = value
        scenario = run_seir_scenario(cfg)
        scenario["variant"] = label
        scenario["latent_infectiousness"] = value
        rows.append(scenario)
    return rows


def write_latent_comparison(path, rows):
    """Write output/results/latent_period_comparison.txt."""
    lines = ["LATENT PERIOD COMPARISON (infectiousness during the incubation period)", ""]
    for row in rows:
        lines.append(f"Variant: {row['variant']}")
        lines.append(f"  latent infectiousness factor = {row['latent_infectiousness']:.3g}")
        lines.append(f"  basic reproduction number R0 = {row['basic_reproduction_number']:.4f}")
        lines.append(f"  peak infectious individuals = {row['peak_infected']:.1f} "
                     f"at day {row['peak_day']}")
        lines.append(f"  final epidemic size (recovered) = {row['final_size']:.1f}")
        lines.append("")
    if len(rows) >= 2:
        delta = rows[1]["peak_infected"] - rows[0]["peak_infected"]
        lines.append(f"Change in peak with latent infectiousness: {delta:+.1f} individuals")
    return write_text_lines(path, lines)


def compare_isolation_strategies(spatial_config, runs=3):
    """Compare spatial epidemics with and without isolation, averaged over seeds.

    Returns:
        dict with per-strategy means and the relative reduction in total infections.
    """
    base_seed = int(spatial_config.get("seed") or 0)
    strategies = {"no_isolation": {"v1": 0.0, "v2": 0.0}, "isolation": {}}
    summary = {}
    for label, overrides in strategies.items():
        peaks, totals, isolated_peaks = [], [], []
        for k in range(int(runs)):
            cfg = dict(spatial_config)
            cfg.update(overrides)
            cfg["seed"] = base_seed + k
            result = SpatialBrownianModel(cfg).run_simulation()
            peaks.append(float(np.max(result["I"])))
            totals.append(float(result["E"][-1] + result["I"][-1] + result["R"][-1]))
            isolated_peaks.append(float(np.max(result["isolated"])))
        summary[label] = {
            "peak_infected_mean": float(np.mean(peaks)),
            "total_infected_mean": float(np.mean(totals)),
            "peak_isolated_mean": float(np.mean(isolated_peaks)),
        }
    base_total = summary["no_isolation"]["total_infected_mean"]
    iso_total = summary["isolation"]["total_infected_mean"]
    summary["reduction_in_total_infections_pct"] = _pct_change(0.0, 1.0) if base_total == 0 \
        else (base_total - iso_total) / base_total * 100.0
    return summary
