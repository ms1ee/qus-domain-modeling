"""Model evaluation: sensitivity analysis, prediction error metrics, model comparison,
and the latent-period (infectiousness during incubation) comparison."""

import numpy as np
import pandas as pd

from config import write_text_lines
from models.base_model import merge_config
from models.seir_model import SEIRModel
from models.sir_model import SIRModel

SENSITIVITY_METRICS = ("peak_infected", "final_size_fraction")


def compute_prediction_error(observed, predicted):
    """Return (MSE, MAE) between observed and predicted series as a dict."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: observed {obs.shape} vs predicted {pred.shape}")
    if obs.size == 0:
        raise ValueError("cannot compute prediction error on empty series")
    diff = pred - obs
    return {"mse": float(np.mean(diff ** 2)), "mae": float(np.mean(np.abs(diff)))}


def summarize_trajectory(traj, population):
    """Peak infected count, day of peak and final epidemic size fraction."""
    infected = np.asarray(traj["I"], dtype=float)
    susceptible = np.asarray(traj["S"], dtype=float)
    return {
        "peak_infected": float(infected.max()),
        "peak_day": int(np.argmax(infected)),
        "final_size_fraction": float((population - susceptible[-1]) / population),
    }


def _find_row(rows, parameter, percent):
    for row in rows:
        if row["parameter"] == parameter and not row["error"]:
            if abs(row["perturbation_percent"] - percent) < 1e-9:
                return row
    return None


def run_sensitivity_analysis(base_config=None, parameters=("beta", "gamma"),
                             perturbations=(-0.2, -0.1, 0.0, 0.1, 0.2)):
    """Vary each parameter of the SIR model by the given relative perturbations.

    Returns a list of row dictionaries (one per parameter and perturbation).
    Invalid configurations are recorded in the "error" column instead of stopping the run.
    """
    base = merge_config(SIRModel.DEFAULT_CONFIG, base_config)
    rows = []
    for name in parameters:
        if name not in base:
            raise ValueError(f"unknown SIR parameter for sensitivity analysis: {name}")
        base_value = base[name]
        for pct in perturbations:
            cfg = dict(base)
            cfg[name] = base_value * (1.0 + pct)
            row = {
                "parameter": name,
                "perturbation_percent": round(pct * 100.0, 6),
                "parameter_value": cfg[name],
                "peak_infected": np.nan,
                "peak_day": np.nan,
                "final_size_fraction": np.nan,
                "basic_reproduction_number": np.nan,
                "error": "",
            }
            try:
                model = SIRModel(cfg)
                row.update(summarize_trajectory(model.run_simulation(), model.N))
                row["basic_reproduction_number"] = model.basic_reproduction_number
            except ValueError as exc:
                row["error"] = str(exc)
            rows.append(row)
    return rows


def compute_elasticities(rows, parameters=("beta", "gamma"), metrics=SENSITIVITY_METRICS):
    """Elasticity of each metric with respect to each parameter, using the +/-10% runs.

    elasticity = ((y+ - y-) / y0) / ((p+ - p-) / p0)
    """
    result = {}
    for name in parameters:
        base = _find_row(rows, name, 0.0)
        plus = _find_row(rows, name, 10.0)
        minus = _find_row(rows, name, -10.0)
        if base is None or plus is None or minus is None:
            result[name] = {m: float("nan") for m in metrics}
            continue
        dp = (plus["parameter_value"] - minus["parameter_value"]) / base["parameter_value"]
        per_metric = {}
        for metric in metrics:
            y0 = base[metric]
            dy = (plus[metric] - minus[metric]) / y0 if y0 else float("nan")
            per_metric[metric] = float(dy / dp) if dp else float("nan")
        result[name] = per_metric
    return result


def save_sensitivity_csv(rows, path):
    """Save the sensitivity rows as a CSV file."""
    frame = pd.DataFrame(rows, columns=[
        "parameter", "perturbation_percent", "parameter_value", "peak_infected", "peak_day",
        "final_size_fraction", "basic_reproduction_number", "error",
    ])
    frame.to_csv(path, index=False)
    return path


def write_sensitivity_summary(elasticities, path):
    """Write a plain-text sensitivity summary with the elasticity values."""
    lines = [
        "Sensitivity analysis summary (SIR model)",
        "Elasticity = relative change of output per relative change of parameter (+/-10%).",
        "",
    ]
    for name, metrics in elasticities.items():
        for metric, value in metrics.items():
            lines.append(f"{name} -> {metric}: elasticity = {value:.4f}")
    if elasticities:
        ranked = sorted(
            elasticities.items(),
            key=lambda item: abs(item[1].get("peak_infected", 0.0)) if item[1].get("peak_infected") == item[1].get("peak_infected") else 0.0,
            reverse=True,
        )
        lines.append("")
        lines.append("Most influential parameter on peak infections: " + ranked[0][0])
    return write_text_lines(path, lines)


def compare_models(observed, predictions):
    """Compute MSE and MAE for each model prediction.

    predictions: mapping from model name to predicted series.
    Returns (rows, best_model_name) where the best model minimises MSE.
    """
    rows = []
    for name, predicted in predictions.items():
        errors = compute_prediction_error(observed, predicted)
        rows.append({"model": name, "mse": errors["mse"], "mae": errors["mae"]})
    if not rows:
        raise ValueError("no model predictions supplied for comparison")
    best = min(rows, key=lambda row: row["mse"])
    return rows, best["model"]


def write_model_comparison(rows, best_model, path, notes=None):
    """Write output/results/model_comparison.txt."""
    lines = ["Model prediction accuracy comparison (against observed active infections I)", ""]
    lines.append(f"{'model':<12}{'MSE':>18}{'MAE':>18}")
    for row in rows:
        lines.append(f"{row['model']:<12}{row['mse']:>18.4f}{row['mae']:>18.4f}")
    lines.append("")
    lines.append(f"Best model (lowest MSE): {best_model}")
    if notes:
        lines.append("")
        lines.extend(notes)
    return write_text_lines(path, lines)


def latent_period_comparison(base_config=None, epsilons=(0.0, 1.0)):
    """Compare SEIR runs with and without infectiousness during the latent period.

    epsilon is the relative infectiousness of exposed individuals; epsilon = 0 means
    latent individuals cannot transmit.  Returns a list of row dictionaries.
    """
    base = merge_config(SEIRModel.DEFAULT_CONFIG, base_config)
    rows = []
    for eps in epsilons:
        cfg = dict(base)
        cfg["latent_infectiousness"] = float(eps)
        model = SEIRModel(cfg)
        traj = model.run_simulation()
        metrics = summarize_trajectory(traj, model.N)
        rows.append({
            "scenario": "infectious during latent period" if eps > 0 else "not infectious during latent period",
            "latent_infectiousness": float(eps),
            "infectious_during_latent_period": bool(eps > 0),
            "peak_infected": metrics["peak_infected"],
            "peak_day": metrics["peak_day"],
            "final_size_fraction": metrics["final_size_fraction"],
            "R0_basic": traj["R0_basic"],
        })
    return rows


def write_latent_period_comparison(rows, path):
    """Write output/results/latent_period_comparison.txt."""
    lines = ["Latent-period infectiousness comparison (SEIR model)", ""]
    for row in rows:
        lines.append(f"Scenario: {row['scenario']}")
        lines.append(f"  latent infectiousness epsilon = {row['latent_infectiousness']:.2f}")
        lines.append(f"  infectious during latent period = {row['infectious_during_latent_period']}")
        lines.append(f"  peak infected = {row['peak_infected']:.2f} at day {row['peak_day']}")
        lines.append(f"  final epidemic size fraction = {row['final_size_fraction']:.4f}")
        lines.append(f"  basic reproduction number = {row['R0_basic']:.4f}")
        lines.append("")
    if len(rows) >= 2:
        diff = rows[-1]["final_size_fraction"] - rows[0]["final_size_fraction"]
        lines.append(f"Change in final epidemic size when latent individuals are infectious: {diff:+.4f}")
    return write_text_lines(path, lines)
