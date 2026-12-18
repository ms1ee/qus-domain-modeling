"""Model evaluation: sensitivity analysis, prediction error metrics,
latent-period comparison and the analysis summary report."""

import os

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")


def summarize_epidemic(result: dict) -> dict:
    """Peak infected, peak day, final recovered and basic reproduction number."""
    I = np.asarray(result["I"], dtype=float)
    return {
        "peak_infected": float(I.max()),
        "peak_day": int(np.argmax(I)),
        "final_recovered": float(result["R"][-1]),
        "R0_basic": float(result["R0_basic"]),
    }


def run_sensitivity(base_config: dict, factors, csv_path: str, summary_path: str):
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each parameter in SENSITIVITY_PARAMETERS is scaled by the given factors.
    The elasticity of an output y with respect to parameter x is
    ((y_hi - y_lo) / y_base) / (f_hi - f_lo).

    Returns
    -------
    (DataFrame of all runs, dict param -> {metric: elasticity})
    """
    factors = sorted(set(float(f) for f in factors) | {1.0})
    base_summary = summarize_epidemic(SEIRModel(base_config).run_simulation())

    rows = []
    elasticities = {}
    for param in SENSITIVITY_PARAMETERS:
        per_factor = {}
        for f in factors:
            cfg = dict(base_config)
            cfg[param] = base_config[param] * f
            summary = summarize_epidemic(SEIRModel(cfg).run_simulation())
            rows.append({"parameter": param, "factor": f, "value": cfg[param], **summary})
            per_factor[f] = summary
        lo, hi = factors[0], factors[-1]
        span = hi - lo
        elasticities[param] = {}
        for metric in ("peak_infected", "final_recovered"):
            base_val = base_summary[metric]
            if base_val == 0 or span == 0:
                e = float("nan")
            else:
                e = ((per_factor[hi][metric] - per_factor[lo][metric]) / base_val) / span
            elasticities[param][metric] = e

    os.makedirs(os.path.dirname(csv_path) or ".", exist_ok=True)
    df = pd.DataFrame(rows)
    df.to_csv(csv_path, index=False)

    lines = [
        "Sensitivity analysis of the SEIR model (one-at-a-time)",
        f"Base parameters: beta={base_config['beta']}, sigma={base_config['sigma']}, "
        f"gamma={base_config['gamma']}, r={base_config['r']}",
        f"Factors applied: {', '.join(str(f) for f in factors)}",
        f"Baseline: peak infected={base_summary['peak_infected']:.2f}, "
        f"final recovered={base_summary['final_recovered']:.2f}, "
        f"R0={base_summary['R0_basic']:.3f}",
        "",
        "Elasticities (relative output change per relative parameter change):",
    ]
    for param in SENSITIVITY_PARAMETERS:
        e = elasticities[param]
        lines.append(
            f"  {param}: peak_infected = {e['peak_infected']:.4f}, "
            f"final_recovered = {e['final_recovered']:.4f}"
        )
    os.makedirs(os.path.dirname(summary_path) or ".", exist_ok=True)
    with open(summary_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return df, elasticities


def _mse(pred, obs):
    pred = np.asarray(pred, dtype=float)
    obs = np.asarray(obs, dtype=float)
    if pred.shape != obs.shape:
        raise ValueError("prediction and observation lengths differ")
    return float(np.mean((pred - obs) ** 2))


def _mae(pred, obs):
    pred = np.asarray(pred, dtype=float)
    obs = np.asarray(obs, dtype=float)
    if pred.shape != obs.shape:
        raise ValueError("prediction and observation lengths differ")
    return float(np.mean(np.abs(pred - obs)))


def compare_models(estimates: dict, observed_I, observed_R, path: str) -> dict:
    """Compute MSE and MAE of each fitted model against the observed data.

    Returns
    -------
    dict with "metrics" (model -> metric dict) and "best_model" (lowest MSE on I).
    """
    metrics = {}
    for name, est in estimates.items():
        preds = est["predictions"]
        entry = {"MSE_I": _mse(preds[0], observed_I), "MAE_I": _mae(preds[0], observed_I)}
        if len(preds) > 1:
            entry["MSE_R"] = _mse(preds[1], observed_R)
            entry["MAE_R"] = _mae(preds[1], observed_R)
        metrics[name] = entry
    best = min(metrics, key=lambda k: metrics[k]["MSE_I"]) if metrics else None

    lines = ["Model prediction accuracy comparison", ""]
    for name, entry in metrics.items():
        parts = [f"{k} = {v:.4f}" for k, v in entry.items()]
        lines.append(f"{name}: " + ", ".join(parts))
    lines.append("")
    lines.append(f"Best model on infected counts (lowest MSE_I): {best}")
    lines.append(
        "Conclusion: the model with the smallest prediction error is the most "
        "consistent with the observed data over the study period."
    )
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return {"metrics": metrics, "best_model": best}


def compare_latent_infectiousness(base_config: dict, path: str) -> dict:
    """Compare SEIR runs without and with infectiousness during the incubation period."""
    scenarios = {
        "without_incubation_infectiousness": 0.0,
        "with_incubation_infectiousness": 1.0,
    }
    results = {}
    for name, factor in scenarios.items():
        cfg = dict(base_config)
        cfg["latent_infectiousness"] = factor
        summary = summarize_epidemic(SEIRModel(cfg).run_simulation())
        summary["latent_infectiousness"] = factor
        results[name] = summary

    lines = ["Comparison of models with and without incubation-period infectiousness", ""]
    for name, s in results.items():
        lines.append(
            f"{name} (factor={s['latent_infectiousness']}): peak infected = "
            f"{s['peak_infected']:.2f} on day {s['peak_day']}, "
            f"final recovered = {s['final_recovered']:.2f}, R0 = {s['R0_basic']:.3f}"
        )
    a = results["without_incubation_infectiousness"]["final_recovered"]
    b = results["with_incubation_infectiousness"]["final_recovered"]
    lines.append("")
    lines.append(
        f"Difference in final recovered (with - without): {b - a:.2f}; infectiousness "
        "during incubation accelerates and enlarges the epidemic."
    )
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return results


def write_analysis_summary(path: str, sections) -> str:
    """Write the analysis summary report.

    sections: iterable of (title, list_of_lines).
    """
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("Analysis Summary\n================\n\n")
        for title, lines in sections:
            fh.write(title + "\n" + "-" * len(title) + "\n")
            for line in lines:
                fh.write(line + "\n")
            fh.write("\n")
    return path
