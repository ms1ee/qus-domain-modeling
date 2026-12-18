"""Model evaluation: prediction errors, parameter sensitivity and latent-period comparison."""

import os

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from models.sir_model import SIRModel


def _write_text(path, lines):
    """Write a list of lines to a text file, creating directories if needed."""
    try:
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
    except OSError as exc:
        raise OSError(f"cannot write {path}: {exc}") from exc


def prediction_errors(observed, predicted):
    """Mean squared error, mean absolute error and RMSE of a prediction."""
    obs = np.asarray(observed, dtype=float).ravel()
    pred = np.asarray(predicted, dtype=float).ravel()
    if obs.size != pred.size:
        raise ValueError("observed and predicted series must have equal length")
    if obs.size == 0:
        raise ValueError("empty series")
    error = pred - obs
    mse = float(np.mean(error ** 2))
    return {"MSE": mse, "MAE": float(np.mean(np.abs(error))), "RMSE": float(np.sqrt(mse))}


def compare_models(observed_I, observed_R, predictions, output_path):
    """Compare models by prediction error.

    predictions: dict mapping model name to {"I": array, "R": array}.
    Writes a comparison table and conclusion to output_path.
    """
    rows = []
    for name, pred in predictions.items():
        err_i = prediction_errors(observed_I, pred["I"])
        err_r = prediction_errors(observed_R, pred["R"])
        rows.append({
            "model": name,
            "MSE_I": err_i["MSE"], "MAE_I": err_i["MAE"],
            "MSE_R": err_r["MSE"], "MAE_R": err_r["MAE"],
        })
    table = pd.DataFrame(rows)
    best = table.sort_values("MSE_I").iloc[0]["model"] if not table.empty else "none"
    lines = [
        "Model comparison against Hubei Province data",
        "Infected (I) and removed (R) series; MSE and MAE of model predictions",
        "=" * 60,
        table.to_string(index=False, float_format=lambda v: f"{v:.4f}"),
        "",
        f"Conclusion: {best} gives the smallest MSE on the infected series.",
    ]
    _write_text(output_path, lines)
    return table


def outcome_metrics(result, population):
    """Peak infected, peak day, final removed count and final epidemic size."""
    infected = np.asarray(result["I"], dtype=float)
    peak_index = int(np.argmax(infected))
    return {
        "peak_I": float(infected[peak_index]),
        "peak_day": peak_index,
        "final_R": float(result["R"][-1]),
        "final_size": float(population - result["S"][-1]),
    }


def _sensitivity_index(base_metrics, metrics_by_change, key):
    """Normalised sensitivity index from a central difference of +/-10% changes."""
    low = metrics_by_change.get(-0.1)
    high = metrics_by_change.get(0.1)
    base = base_metrics[key]
    if low is None or high is None or base == 0:
        return float("nan")
    return ((high[key] - low[key]) / base) / 0.2


def sensitivity_analysis(sir_config, seir_config, output_csv, summary_path,
                         changes=(-0.2, -0.1, 0.1, 0.2)):
    """Vary each parameter by the given relative changes and record outcomes.

    Returns (DataFrame of all runs, list of sensitivity index dictionaries).
    """
    specs = (
        ("SIR", SIRModel, sir_config, ("beta", "gamma")),
        ("SEIR", SEIRModel, seir_config, ("beta", "sigma", "gamma")),
    )
    rows = []
    indices = []
    for name, model_cls, base, parameters in specs:
        population = float(base["N"])
        base_metrics = outcome_metrics(model_cls(base).run_simulation(), population)
        for param in parameters:
            base_value = float(base[param])
            metrics_by_change = {}
            for change in changes:
                cfg = dict(base)
                cfg[param] = base_value * (1.0 + change)
                metrics = outcome_metrics(model_cls(cfg).run_simulation(), population)
                metrics_by_change[change] = metrics
                rows.append({
                    "model": name,
                    "parameter": param,
                    "base_value": base_value,
                    "relative_change": change,
                    "parameter_value": cfg[param],
                    **metrics,
                })
            indices.append({
                "model": name,
                "parameter": param,
                "index_peak_I": _sensitivity_index(base_metrics, metrics_by_change, "peak_I"),
                "index_final_size": _sensitivity_index(base_metrics, metrics_by_change, "final_size"),
            })

    table = pd.DataFrame(rows)
    try:
        directory = os.path.dirname(output_csv)
        if directory:
            os.makedirs(directory, exist_ok=True)
        table.to_csv(output_csv, index=False)
    except OSError as exc:
        raise OSError(f"cannot write {output_csv}: {exc}") from exc

    lines = [
        "Sensitivity analysis summary",
        "Normalised sensitivity index S = (dY/Y) / (dP/P), central difference with +/-10% changes.",
        "|S| > 1 indicates high sensitivity; |S| < 0.1 indicates low sensitivity.",
        "=" * 60,
    ]
    for item in indices:
        def _fmt(value):
            return "nan" if np.isnan(value) else f"{value:.4f}"
        magnitude = abs(item["index_peak_I"]) if not np.isnan(item["index_peak_I"]) else float("nan")
        if np.isnan(magnitude):
            level = "not evaluable"
        elif magnitude > 1:
            level = "high"
        elif magnitude < 0.1:
            level = "low"
        else:
            level = "moderate"
        lines.append(f"{item['model']} {item['parameter']}: S(peak_I)={_fmt(item['index_peak_I'])}, "
                     f"S(final_size)={_fmt(item['index_final_size'])} -> {level} sensitivity")
    lines.append("")
    lines.append("Outcomes for every run:")
    lines.append(table.to_string(index=False, float_format=lambda v: f"{v:.4f}"))
    _write_text(summary_path, lines)
    return table, indices


def latent_period_comparison(configs, output_path):
    """Compare SEIR outcomes with and without infectiousness during incubation.

    configs: dict mapping a label to a base SEIR configuration.
    Returns the DataFrame of results.
    """
    rows = []
    for label, base in configs.items():
        for k, description in ((0.0, "without latent infectiousness"),
                               (1.0, "with latent infectiousness")):
            cfg = dict(base)
            cfg["latent_infectiousness"] = k
            model = SEIRModel(cfg)
            result = model.run_simulation()
            metrics = outcome_metrics(result, float(model.N))
            rows.append({
                "parameter_set": label,
                "scenario": description,
                "latent_infectiousness": k,
                "R0_basic": result["R0_basic"],
                **metrics,
            })
    table = pd.DataFrame(rows)
    lines = [
        "Comparison of infectiousness during the incubation (latent) period",
        "=" * 60,
        table.to_string(index=False, float_format=lambda v: f"{v:.4f}"),
        "",
    ]
    for label in configs:
        subset = table[table["parameter_set"] == label]
        if len(subset) == 2:
            without, with_latent = subset.iloc[0], subset.iloc[1]
            diff = with_latent["peak_I"] - without["peak_I"]
            lines.append(f"{label}: including latent infectiousness changes the peak infected "
                         f"count by {diff:+.2f} and the final size by "
                         f"{with_latent['final_size'] - without['final_size']:+.2f}.")
    _write_text(output_path, lines)
    return table
