"""Prediction error metrics, sensitivity analysis, latent-period and isolation comparisons."""

import numpy as np
import pandas as pd

from config import get_model_parameters
from io_utils import write_lines
from models.seir_model import SEIRModel
from models.spatial_brownian_model import SpatialBrownianModel

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")
RELATIVE_CHANGES = (-0.2, -0.1, 0.1, 0.2)


class PredictionError:
    """MSE and MAE of one model's predictions."""

    def __init__(self, modelName, mse, mae):
        self.modelName = modelName
        self.mse = float(mse)
        self.mae = float(mae)


class LatentPeriodComparison:
    """Summary of the SEIR comparison with and without latent infectiousness."""

    def __init__(self, outputFile, peakDifference):
        self.outputFile = str(outputFile)
        self.peakDifference = float(peakDifference)


def compute_prediction_errors(observed, predictions):
    """Compute MSE and MAE of each prediction series against the observations.

    ``predictions`` maps model names to arrays; only the overlapping prefix is compared.
    """
    obs = np.asarray(observed, dtype=float)
    errors = []
    for name, prediction in predictions.items():
        pred = np.asarray(prediction, dtype=float)
        n = min(len(obs), len(pred))
        if n == 0:
            raise ValueError(f"no overlapping samples for model '{name}'")
        diff = pred[:n] - obs[:n]
        errors.append(PredictionError(name, float(np.mean(diff ** 2)),
                                      float(np.mean(np.abs(diff)))))
    return errors


def write_model_comparison(errors, path, observed_description="cumulative confirmed cases"):
    """Write the MSE/MAE table and the best model (lowest MSE) to ``path``."""
    ordered = sorted(errors, key=lambda item: item.mse)
    lines = [
        "Model prediction comparison",
        "=" * 60,
        f"Observed series: {observed_description}",
        f"{'model':<12}{'MSE':>26}{'MAE':>26}",
    ]
    for item in errors:
        lines.append(f"{item.modelName:<12}{item.mse:>26.4f}{item.mae:>26.4f}")
    if ordered:
        lines.append("")
        lines.append(f"Best model by MSE: {ordered[0].modelName}")
    return write_lines(path, lines)


def _seir_metrics(config):
    """Peak infection size and day, final recovered and basic reproduction number."""
    result = SEIRModel(config).run_simulation()
    infected = result["I"]
    peak_index = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[peak_index]),
        "peak_day": peak_index,
        "final_recovered": float(result["R"][-1]),
        "R0_basic": float(result["R0_basic"]),
    }


def run_sensitivity_analysis(base_config=None, parameters=SENSITIVITY_PARAMETERS,
                             relative_changes=RELATIVE_CHANGES):
    """One-at-a-time relative perturbation of SEIR parameters.

    Returns a DataFrame with a "baseline" row followed by one row per parameter and change.
    """
    base = dict(get_model_parameters("SEIR") if base_config is None else base_config)
    rows = [dict(parameter="baseline", base_value=np.nan, perturbation=0.0,
                 perturbed_value=np.nan, **_seir_metrics(base))]
    for name in parameters:
        if name not in base:
            raise KeyError(f"unknown parameter '{name}'")
        base_value = float(base[name])
        for change in relative_changes:
            cfg = dict(base)
            cfg[name] = base_value * (1.0 + change)
            metrics = _seir_metrics(cfg)
            rows.append(dict(parameter=name, base_value=base_value, perturbation=change,
                             perturbed_value=cfg[name], **metrics))
    return pd.DataFrame(rows)


def write_sensitivity_outputs(df, csv_path, summary_path):
    """Save the sensitivity table as CSV and a text summary of elasticities."""
    csv_path = str(csv_path)
    import os
    os.makedirs(os.path.dirname(os.path.abspath(csv_path)), exist_ok=True)
    df.to_csv(csv_path, index=False)
    base_row = df[df["parameter"] == "baseline"].iloc[0]
    base_peak = float(base_row["peak_infected"])
    lines = ["Sensitivity analysis of SEIR parameters (peak infected)", "=" * 60,
             f"Baseline peak infected: {base_peak:.2f} on day {int(base_row['peak_day'])}",
             f"Baseline final recovered: {float(base_row['final_recovered']):.2f}",
             f"Baseline R0: {float(base_row['R0_basic']):.4f}", ""]
    lines.append(f"{'parameter':<10}{'elasticity(peak)':>20}{'max |dPeak|%':>18}{'elasticity(R)':>18}")
    base_final = float(base_row["final_recovered"])
    for name in [p for p in df["parameter"].unique() if p != "baseline"]:
        sub = df[df["parameter"] == name]
        change = sub["perturbation"].to_numpy(dtype=float)
        rel_peak = sub["peak_infected"].to_numpy(dtype=float) / base_peak - 1.0 if base_peak else np.zeros(len(sub))
        rel_final = sub["final_recovered"].to_numpy(dtype=float) / base_final - 1.0 if base_final else np.zeros(len(sub))
        elasticity_peak = float(np.polyfit(change, rel_peak, 1)[0]) if len(change) > 1 else float("nan")
        elasticity_final = float(np.polyfit(change, rel_final, 1)[0]) if len(change) > 1 else float("nan")
        max_change = 100.0 * float(np.max(np.abs(rel_peak))) if len(rel_peak) else 0.0
        lines.append(f"{name:<10}{elasticity_peak:>20.4f}{max_change:>18.2f}{elasticity_final:>18.4f}")
    lines.append("")
    lines.append("Elasticity > 0 means the output grows with the parameter; |value| ranks influence.")
    return write_lines(summary_path, lines)


def compare_latent_period(config=None, path=None):
    """Compare SEIR runs with and without infectiousness during the latent period."""
    base = dict(get_model_parameters("SEIR") if config is None else config)
    without = SEIRModel(dict(base, infectious_during_latent=False)).run_simulation()
    with_latent = SEIRModel(dict(base, infectious_during_latent=True)).run_simulation()
    peak_without = float(np.max(without["I"]))
    peak_with = float(np.max(with_latent["I"]))
    day_without = int(np.argmax(without["I"]))
    day_with = int(np.argmax(with_latent["I"]))
    difference = peak_with - peak_without
    lines = [
        "Latent-period infectiousness comparison (SEIR)", "=" * 60,
        f"{'scenario':<28}{'peak I':>14}{'peak day':>12}{'final R':>14}{'R0':>10}",
        f"{'E not infectious':<28}{peak_without:>14.2f}{day_without:>12d}"
        f"{float(without['R'][-1]):>14.2f}{without['R0_basic']:>10.3f}",
        f"{'E infectious (weight w)':<28}{peak_with:>14.2f}{day_with:>12d}"
        f"{float(with_latent['R'][-1]):>14.2f}{with_latent['R0_basic']:>10.3f}",
        "",
        f"Peak difference (with - without): {difference:.2f}",
        f"Latent infectivity weight w: {base.get('latent_infectivity', 0.5)}",
    ]
    if path is not None:
        write_lines(path, lines)
    return LatentPeriodComparison(path if path is not None else "", difference)


def _spatial_metrics(result, population):
    """Peak infection, cumulative infections and final recovered of a spatial run."""
    infected = result["I"]
    return {
        "peak_infected": float(np.max(infected)),
        "peak_day": int(np.argmax(infected)),
        "cumulative_infected": float(population - result["S"][-1]),
        "final_recovered": float(result["R"][-1]),
    }


def compare_spatial_isolation(config):
    """Run the spatial model with and without isolation and compare the outcomes.

    Returns {"with_isolation": metrics, "without_isolation": metrics,
             "with_result": full result of the isolation run}.
    """
    population = int(config["num_individuals"])
    with_result = SpatialBrownianModel(dict(config, isolation_enabled=True)).run_simulation()
    without_result = SpatialBrownianModel(dict(config, isolation_enabled=False)).run_simulation()
    return {
        "with_isolation": _spatial_metrics(with_result, population),
        "without_isolation": _spatial_metrics(without_result, population),
        "with_result": with_result,
    }


def write_analysis_summary(path, sections):
    """Write the analysis report; ``sections`` is a list of (title, list_of_lines)."""
    lines = ["Analysis summary: Markov chain / Brownian motion infectious disease models",
             "=" * 72, ""]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body)
        lines.append("")
    return write_lines(path, lines)
