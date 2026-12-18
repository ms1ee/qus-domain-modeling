"""Model evaluation: prediction errors, parameter sensitivity and latent-period studies."""

import csv
import math
from pathlib import Path

import numpy as np

from models.seir_model import SEIRModel

SENSITIVE_PARAMETERS = ("beta", "sigma", "gamma", "r")


def _write_lines(path, lines):
    """Write text lines to a file, creating the parent directory if needed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return str(path)


def _aligned(observed, predicted):
    """Return finite, equal-length observed and predicted arrays."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    n = min(len(obs), len(pred))
    obs, pred = obs[:n], pred[:n]
    mask = np.isfinite(obs) & np.isfinite(pred)
    if not mask.any():
        raise ValueError("no finite overlapping values to evaluate")
    return obs[mask], pred[mask]


def mean_squared_error(observed, predicted):
    """Mean squared error between observed and predicted series."""
    obs, pred = _aligned(observed, predicted)
    return float(np.mean((obs - pred) ** 2))


def mean_absolute_error(observed, predicted):
    """Mean absolute error between observed and predicted series."""
    obs, pred = _aligned(observed, predicted)
    return float(np.mean(np.abs(obs - pred)))


def compare_models(observed, predictions, path):
    """Compare model predictions of active infections using MSE and MAE.

    Parameters
    ----------
    observed : array-like
        Observed active infections.
    predictions : dict
        Model name -> predicted series.
    path : str or Path
        Output text file (results/model_comparison.txt).

    Returns
    -------
    list of dict
        One row per model with keys "model", "mse", "mae".
    """
    rows = []
    for name, pred in predictions.items():
        rows.append({"model": name,
                     "mse": mean_squared_error(observed, pred),
                     "mae": mean_absolute_error(observed, pred)})
    lines = ["Model comparison: prediction of daily active infections (Hubei)",
             f"{'model':<10}{'MSE':>18}{'MAE':>18}"]
    for row in rows:
        lines.append(f"{row['model']:<10}{row['mse']:>18.6g}{row['mae']:>18.6g}")
    if rows:
        best = min(rows, key=lambda row: row["mse"])
        lines.append("")
        lines.append(f"Conclusion: {best['model']} has the lowest MSE ({best['mse']:.6g}) "
                     "and is the most accurate of the compared models on this data.")
    _write_lines(path, lines)
    return rows


def _seir_metrics(config):
    """Run an SEIR simulation and return the peak and final-size metrics."""
    result = SEIRModel(config).run_simulation()
    infected = result["I"]
    return {
        "peak_infected": float(np.max(infected)),
        "final_size": float(result["R"][-1]),
        "peak_day": float(result["time"][int(np.argmax(infected))]),
    }


def run_sensitivity(base_config, factors, csv_path, summary_path):
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each parameter in SENSITIVE_PARAMETERS is multiplied by each factor.  The
    elasticity of the peak infected count and final size with respect to each
    parameter is estimated from the smallest and largest factors.

    Returns the list of summary lines written to summary_path.
    """
    base = dict(base_config)
    base_metrics = _seir_metrics(base)
    rows = []
    for name in SENSITIVE_PARAMETERS:
        base_value = float(base[name])
        for factor in factors:
            cfg = dict(base)
            cfg[name] = base_value * float(factor)
            try:
                metrics = _seir_metrics(cfg)
            except ValueError:
                continue  # invalid perturbed configuration is skipped
            for metric_name in ("peak_infected", "final_size"):
                rows.append({"parameter_name": name,
                             "factor": factor,
                             "varied_value": cfg[name],
                             "metric_name": metric_name,
                             "output_metric": metrics[metric_name]})

    csv_path = Path(csv_path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with open(csv_path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["parameter_name", "factor", "varied_value",
                                                    "metric_name", "output_metric"])
        writer.writeheader()
        writer.writerows(rows)

    lo, hi = min(factors), max(factors)
    summary = [
        "Sensitivity analysis of the SEIR model",
        f"Base peak infected = {base_metrics['peak_infected']:.2f}, "
        f"base final size = {base_metrics['final_size']:.2f}",
        f"Factors applied: {', '.join(str(f) for f in factors)}",
        "Elasticity = (relative change of output) / (relative change of parameter)",
        "",
    ]
    elasticities = []
    for name in SENSITIVE_PARAMETERS:
        lo_m = [r for r in rows if r["parameter_name"] == name and r["factor"] == lo
                and r["metric_name"] == "peak_infected"]
        hi_m = [r for r in rows if r["parameter_name"] == name and r["factor"] == hi
                and r["metric_name"] == "peak_infected"]
        if not lo_m or not hi_m or hi == lo or base_metrics["peak_infected"] <= 0:
            summary.append(f"{name}: elasticity not available")
            continue
        rel_out = (hi_m[0]["output_metric"] - lo_m[0]["output_metric"]) / base_metrics["peak_infected"]
        rel_in = (hi - lo)
        elasticity = rel_out / rel_in
        elasticities.append((abs(elasticity), name, elasticity))
        summary.append(f"{name}: elasticity of peak infected = {elasticity:.4f}")
    if elasticities:
        most = max(elasticities)[1]
        summary.append("")
        summary.append(f"Most influential parameter on peak infected: {most}")
    _write_lines(summary_path, summary)
    return summary


def latent_period_comparison(base_config, path):
    """Compare SEIR with and without infectiousness during the incubation period.

    Returns a dict with peak values, peak days, final sizes and the peak
    infected difference (with minus without latent infectiousness).
    """
    cfg_no = dict(base_config, latent_infectious=False)
    cfg_yes = dict(base_config, latent_infectious=True)
    res_no = SEIRModel(cfg_no).run_simulation()
    res_yes = SEIRModel(cfg_yes).run_simulation()
    summary = {
        "peak_without_latent": float(np.max(res_no["I"])),
        "peak_with_latent": float(np.max(res_yes["I"])),
        "peak_day_without_latent": float(res_no["time"][int(np.argmax(res_no["I"]))]),
        "peak_day_with_latent": float(res_yes["time"][int(np.argmax(res_yes["I"]))]),
        "final_size_without_latent": float(res_no["R"][-1]),
        "final_size_with_latent": float(res_yes["R"][-1]),
    }
    summary["peak_infected_difference"] = (summary["peak_with_latent"]
                                           - summary["peak_without_latent"])
    lines = [
        "Latent period comparison (SEIR)",
        "Model A: exposed individuals are not infectious (standard SEIR)",
        "Model B: exposed individuals are infectious (infection pressure uses I + E)",
        "",
        f"Peak infected, model A: {summary['peak_without_latent']:.2f} "
        f"at day {summary['peak_day_without_latent']:.0f}",
        f"Peak infected, model B: {summary['peak_with_latent']:.2f} "
        f"at day {summary['peak_day_with_latent']:.0f}",
        f"Peak infected difference (B - A): {summary['peak_infected_difference']:.2f}",
        f"Final epidemic size, model A: {summary['final_size_without_latent']:.2f}",
        f"Final epidemic size, model B: {summary['final_size_with_latent']:.2f}",
    ]
    if math.isfinite(summary["peak_infected_difference"]):
        direction = "higher" if summary["peak_infected_difference"] > 0 else "lower"
        lines.append(f"Conclusion: infectiousness during the incubation period makes the "
                     f"peak {direction}.")
    _write_lines(path, lines)
    return summary
