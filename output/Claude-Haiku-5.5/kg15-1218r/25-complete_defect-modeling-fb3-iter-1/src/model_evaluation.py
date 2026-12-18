"""Model evaluation: prediction error, parameter sensitivity and latent-period studies."""

import os

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from reporting import write_lines

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")


def _align(observed, predicted):
    """Return observed and predicted arrays truncated to a common length."""
    obs = np.asarray(observed, dtype=float).ravel()
    pred = np.asarray(predicted, dtype=float).ravel()
    n = min(obs.size, pred.size)
    if n == 0:
        raise ValueError("no overlapping observations to evaluate")
    return obs[:n], pred[:n]


def mean_squared_error(observed, predicted):
    """Mean squared error between two series."""
    obs, pred = _align(observed, predicted)
    return float(np.mean((obs - pred) ** 2))


def mean_absolute_error(observed, predicted):
    """Mean absolute error between two series."""
    obs, pred = _align(observed, predicted)
    return float(np.mean(np.abs(obs - pred)))


def compare_models(observed, predictions, out_path):
    """Compare model predictions with observations and write a text report.

    Parameters
    ----------
    observed : dict
        Variable name -> observed array (for example "I" and "R").
    predictions : dict
        Model name -> dict of predicted arrays with the same variable names.
    out_path : str
        Destination text file.

    Returns a dict with the metric rows, the mean relative MAE ranking, the best
    model name and the conclusion string.
    """
    rows = []
    for model_name, pred in predictions.items():
        for variable, obs in observed.items():
            if variable not in pred:
                continue
            o, p = _align(obs, pred[variable])
            scale = max(float(np.mean(np.abs(o))), 1e-12)
            mae = mean_absolute_error(o, p)
            rows.append({
                "model": model_name,
                "variable": variable,
                "MSE": mean_squared_error(o, p),
                "MAE": mae,
                "relative_MAE": mae / scale,
            })
    if not rows:
        raise ValueError("no predictions could be compared with the observations")

    ranking = {}
    for model_name in predictions:
        values = [row["relative_MAE"] for row in rows if row["model"] == model_name]
        if not values:
            raise ValueError(f"model '{model_name}' has no comparable variables")
        ranking[model_name] = float(np.mean(values))
    best = min(ranking, key=ranking.get)
    conclusion = (
        f"{best} has the smallest mean relative MAE ({ranking[best]:.4f}) and gives the "
        "closest agreement with the observed Hubei data in this in-sample comparison."
    )

    lines = ["Model comparison: prediction accuracy against Hubei COVID-19 data", ""]
    lines.append(f"{'model':<8}{'variable':<10}{'MSE':>18}{'MAE':>16}{'relative_MAE':>16}")
    for row in rows:
        lines.append(
            f"{row['model']:<8}{row['variable']:<10}{row['MSE']:>18.4f}"
            f"{row['MAE']:>16.4f}{row['relative_MAE']:>16.6f}"
        )
    lines.append("")
    lines.append("Mean relative MAE per model:")
    for name, value in ranking.items():
        lines.append(f"  {name}: {value:.6f}")
    lines.append("")
    lines.append(f"Conclusion: {conclusion}")
    write_lines(out_path, lines)
    return {"rows": rows, "ranking": ranking, "best_model": best,
            "conclusion": conclusion}


def summarize_epidemic(out):
    """Return key epidemic indicators from an SEIR-type output dictionary."""
    infectious = np.asarray(out["I"], dtype=float)
    peak_index = int(np.argmax(infectious))
    return {
        "peak_infectious": float(infectious[peak_index]),
        "peak_day": int(np.asarray(out["time"])[peak_index]),
        "final_removed": float(out["R"][-1]),
        "final_susceptible": float(out["S"][-1]),
        "max_exposed": float(np.max(out["E"])),
    }


def run_sensitivity_analysis(base_config, variation, csv_path, summary_path):
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each parameter in SENSITIVITY_PARAMETERS is scaled by (1 - variation),
    1 and (1 + variation). The results are written to a CSV file, and the
    normalised sensitivity (elasticity) of the epidemic peak and final size is
    written to a summary text file.

    Returns a dict mapping parameter name -> (peak elasticity, final-size elasticity).
    """
    if not 0.0 < variation < 1.0:
        raise ValueError("sensitivity variation must lie in (0, 1)")
    base_metrics = summarize_epidemic(SEIRModel(base_config).run_simulation())

    rows = []
    elasticities = {}
    for name in SENSITIVITY_PARAMETERS:
        if name not in base_config:
            raise ValueError(f"base configuration lacks parameter '{name}'")
        cases = {}
        for label, factor in (("minus", 1.0 - variation), ("base", 1.0),
                              ("plus", 1.0 + variation)):
            cfg = dict(base_config)
            cfg[name] = float(base_config[name]) * factor
            out = SEIRModel(cfg).run_simulation()
            metrics = summarize_epidemic(out)
            cases[label] = metrics
            rows.append({
                "parameter": name, "case": label, "factor": factor,
                "value": cfg[name], "R0_basic": out["R0_basic"], **metrics,
            })
        span = 2.0 * variation
        peak_base = base_metrics["peak_infectious"]
        final_base = base_metrics["final_removed"]
        peak_e = (((cases["plus"]["peak_infectious"] - cases["minus"]["peak_infectious"])
                   / peak_base) / span) if peak_base > 0 else 0.0
        final_e = (((cases["plus"]["final_removed"] - cases["minus"]["final_removed"])
                    / final_base) / span) if final_base > 0 else 0.0
        elasticities[name] = (float(peak_e), float(final_e))

    os.makedirs(os.path.dirname(csv_path), exist_ok=True)
    pd.DataFrame(rows).to_csv(csv_path, index=False)

    lines = [
        "Sensitivity analysis summary (SEIR model)",
        f"Parameter variation: +/- {variation * 100:.0f}%",
        f"Base peak infectious: {base_metrics['peak_infectious']:.2f} "
        f"on day {base_metrics['peak_day']}",
        f"Base final removed: {base_metrics['final_removed']:.2f}",
        "",
        "Elasticity = (relative change of output) / (relative change of parameter)",
        f"{'parameter':<10}{'peak elasticity':>18}{'final-size elasticity':>24}",
    ]
    for name, (peak_e, final_e) in elasticities.items():
        lines.append(f"{name:<10}{peak_e:>18.4f}{final_e:>24.4f}")
    most = max(elasticities, key=lambda k: abs(elasticities[k][0]))
    lines.append("")
    lines.append(f"Most influential parameter on the epidemic peak: {most}")
    write_lines(summary_path, lines)
    return elasticities


def compare_latent_infectiousness(base_config, infectiousness, out_path):
    """Compare SEIR models with and without transmission during the incubation period.

    Returns a dict keyed by scenario name with the epidemic indicators.
    """
    if infectiousness <= 0:
        raise ValueError("infectiousness of exposed individuals must be positive")
    scenarios = {
        "without_incubation_infectiousness": 0.0,
        "with_incubation_infectiousness": float(infectiousness),
    }
    results = {}
    for label, factor in scenarios.items():
        cfg = dict(base_config)
        cfg["exposed_infectiousness"] = factor
        out = SEIRModel(cfg).run_simulation()
        metrics = summarize_epidemic(out)
        metrics["R0_basic"] = out["R0_basic"]
        metrics["infectious_during_incubation"] = factor > 0
        results[label] = metrics

    lines = ["Latent-period comparison: infectiousness during incubation (SEIR)", ""]
    for label, metrics in results.items():
        lines.append(f"[{label}]")
        lines.append(f"  infectious during incubation: {metrics['infectious_during_incubation']}")
        lines.append(f"  R0_basic: {metrics['R0_basic']:.4f}")
        lines.append(f"  peak infectious: {metrics['peak_infectious']:.2f} "
                     f"(day {metrics['peak_day']})")
        lines.append(f"  maximum exposed: {metrics['max_exposed']:.2f}")
        lines.append(f"  final removed: {metrics['final_removed']:.2f}")
        lines.append(f"  final susceptible: {metrics['final_susceptible']:.2f}")
        lines.append("")
    base = results["without_incubation_infectiousness"]
    other = results["with_incubation_infectiousness"]
    lines.append(
        "Difference in peak infectious (with - without): "
        f"{other['peak_infectious'] - base['peak_infectious']:.2f}"
    )
    lines.append(
        "Difference in final removed (with - without): "
        f"{other['final_removed'] - base['final_removed']:.2f}"
    )
    write_lines(out_path, lines)
    return results
