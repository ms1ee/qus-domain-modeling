"""Model evaluation: error metrics, consistency checks, sensitivity analysis,
model comparison and the latent-period (incubation infectiousness) study."""

import os

import numpy as np
import pandas as pd

from models.base import is_number
from models.seir_model import SEIRModel

DEFAULT_SENSITIVITY_PARAMS = ("beta", "r", "sigma", "gamma")


def _align(observed, predicted):
    obs = np.asarray(observed, dtype=float).ravel()
    pred = np.asarray(predicted, dtype=float).ravel()
    n = min(obs.size, pred.size)
    if n == 0:
        raise ValueError("no overlapping samples for error computation")
    return obs[:n], pred[:n]


def mean_squared_error(observed, predicted):
    """Mean squared error over the overlapping samples."""
    obs, pred = _align(observed, predicted)
    return float(np.mean((obs - pred) ** 2))


def mean_absolute_error(observed, predicted):
    """Mean absolute error over the overlapping samples."""
    obs, pred = _align(observed, predicted)
    return float(np.mean(np.abs(obs - pred)))


def check_consistency(result, population, keys, rel_tol=1e-3):
    """Result data consistency check: finiteness, non-negativity and conservation of N."""
    issues = []
    arrays = {k: np.asarray(result[k], dtype=float) for k in keys if k in result}
    for key, arr in arrays.items():
        if not np.all(np.isfinite(arr)):
            issues.append(f"{key} contains non-finite values")
        if np.any(arr < -1e-9):
            issues.append(f"{key} has negative values (min={arr.min():.4g})")
    if arrays:
        total = sum(arrays.values())
        deviation = float(np.max(np.abs(total - population)))
        if deviation > rel_tol * population:
            issues.append(f"population not conserved (max deviation {deviation:.4g})")
    return issues


def _write_lines(path, lines):
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path


def _run_seir_summary(config):
    """Run SEIR and summarise peak infection, peak day, final size and R0."""
    result = SEIRModel(config).run_simulation()
    infected = result["I"]
    idx = int(np.argmax(infected))
    summary = {
        "peak_infected": float(infected[idx]),
        "peak_day": float(result["time"][idx]),
        "final_recovered": float(result["R"][-1]),
        "R0_basic": float(result["R0_basic"]),
    }
    return summary, result


def run_sensitivity_analysis(base_config, parameters=DEFAULT_SENSITIVITY_PARAMS, perturbation=0.1):
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each parameter is perturbed by -perturbation and +perturbation. Returns a DataFrame
    of all runs and a dict of normalised sensitivity indices:
    index = (Y(+p) - Y(-p)) / Y_base / (2 * perturbation).
    """
    if not 0 < perturbation < 1:
        raise ValueError("perturbation must lie in (0, 1)")
    base_summary, _ = _run_seir_summary(base_config)
    rows = [{"parameter": "base", "factor": 1.0, "value": None, **base_summary}]
    indices = {}
    for name in parameters:
        if name not in base_config or not is_number(base_config[name]):
            raise ValueError(f"parameter '{name}' is missing or not numeric in base_config")
        pair = {}
        for label, factor in (("minus", 1.0 - perturbation), ("plus", 1.0 + perturbation)):
            cfg = dict(base_config)
            cfg[name] = base_config[name] * factor
            summary, _ = _run_seir_summary(cfg)
            pair[label] = summary
            rows.append({"parameter": name, "factor": factor, "value": cfg[name], **summary})
        indices[name] = {}
        for key in ("peak_infected", "final_recovered"):
            base_value = base_summary[key]
            if base_value == 0:
                indices[name][key] = float("nan")
            else:
                delta = pair["plus"][key] - pair["minus"][key]
                indices[name][key] = delta / base_value / (2.0 * perturbation)
    return pd.DataFrame(rows), indices


def write_sensitivity_outputs(df, indices, perturbation, csv_path, summary_path):
    """Write the sensitivity CSV and a text summary with ranked sensitivity indices."""
    directory = os.path.dirname(csv_path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    df.to_csv(csv_path, index=False)
    ranked = sorted(indices.items(),
                    key=lambda item: abs(item[1]["final_recovered"]) if np.isfinite(
                        item[1]["final_recovered"]) else -1.0,
                    reverse=True)
    lines = [
        "Sensitivity analysis summary (SEIR model)",
        f"Perturbation: +/-{perturbation * 100:.0f}%",
        "Index = relative change of output / relative change of parameter (central difference)",
        "",
    ]
    for name, values in ranked:
        lines.append(
            f"{name}: peak_infected index = {values['peak_infected']:.4f}, "
            f"final_recovered index = {values['final_recovered']:.4f}"
        )
    if ranked:
        lines.append("")
        lines.append(f"Most influential parameter on final epidemic size: {ranked[0][0]}")
    return _write_lines(summary_path, lines)


def compare_predictions(observed, predictions):
    """Compute MSE, RMSE and MAE for each named prediction; sorted by MSE."""
    rows = []
    for name, pred in predictions.items():
        mse = mean_squared_error(observed, pred)
        rows.append({
            "model": name,
            "MSE": mse,
            "RMSE": float(np.sqrt(mse)),
            "MAE": mean_absolute_error(observed, pred),
            "n_samples": int(min(np.asarray(observed).size, np.asarray(pred).size)),
        })
    return pd.DataFrame(rows).sort_values("MSE").reset_index(drop=True)


def write_model_comparison(df, observed_label, path):
    """Write the model comparison table and the best-performing model."""
    lines = [
        "Model prediction accuracy comparison",
        f"Observed series: {observed_label}",
        "",
        df.to_string(index=False, float_format=lambda v: f"{v:.4f}"),
        "",
    ]
    if not df.empty:
        lines.append(f"Best model by MSE: {df.iloc[0]['model']}")
    return _write_lines(path, lines)


def latent_period_comparison(base_config, levels=(0.0, 0.5, 1.0)):
    """Compare SEIR outcomes for different infectiousness levels during the incubation period.

    level 0 means exposed individuals are not infectious (baseline); higher levels
    make the latent period infectious. Returns a DataFrame with change percentages
    relative to the baseline.
    """
    rows = []
    for level in levels:
        cfg = dict(base_config)
        cfg["latent_infectivity"] = float(level)
        summary, _ = _run_seir_summary(cfg)
        rows.append({"latent_infectivity": float(level), **summary})
    df = pd.DataFrame(rows)
    base = df.iloc[0]
    df["peak_change_pct"] = 100.0 * (df["peak_infected"] - base["peak_infected"]) / base["peak_infected"]
    df["final_size_change_pct"] = (
        100.0 * (df["final_recovered"] - base["final_recovered"]) / base["final_recovered"]
    )
    return df


def write_latent_comparison(df, path):
    """Write the latent-period comparison table to a text file."""
    lines = [
        "Infectiousness during the incubation (latent) period: SEIR comparison",
        "latent_infectivity = 0 is the baseline (exposed individuals not infectious)",
        "",
        df.to_string(index=False, float_format=lambda v: f"{v:.4f}"),
    ]
    return _write_lines(path, lines)
