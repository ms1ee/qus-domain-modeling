"""Model evaluation: parameter sensitivity, prediction-error comparison and
the latent-period (infectiousness during incubation) comparison."""

import logging
import math
import os

import numpy as np
import pandas as pd

from models.numerics import rk4_integrate
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.seir_model import SEIRModel
from parameter_estimation import MODEL_SPECS, ParameterEstimator

logger = logging.getLogger(__name__)

SENSITIVITY_FACTORS = (0.8, 0.9, 1.0, 1.1, 1.2)
SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")


def _seir_config(overrides):
    cfg = dict(SEIR_DEFAULTS)
    cfg.update(overrides or {})
    return cfg


def _elasticity(low, high, mid, base_value):
    """Normalised sensitivity index from the +/-10% perturbations."""
    if base_value == 0 or mid == 0 or not math.isfinite(mid):
        return float("nan")
    return ((high - low) / mid) / (1.1 - 0.9)


# ------------------------------------------------------------ sensitivity
def run_sensitivity_analysis(base_config=None):
    """Vary each SEIR parameter by the sensitivity factors and record outputs.

    Returns
    -------
    tuple
        (DataFrame with one row per run, dict parameter -> sensitivity indices)
    """
    base = _seir_config(base_config)
    SEIRModel(base)  # validate the base configuration early
    rows = []
    indices = {}
    for pname in SENSITIVITY_PARAMETERS:
        base_value = float(base[pname])
        metrics = {}
        for factor in SENSITIVITY_FACTORS:
            cfg = dict(base)
            cfg[pname] = base_value * factor
            model = SEIRModel(cfg)
            result = model.run_simulation()
            peak = float(np.max(result["I"]))
            peak_day = int(np.argmax(result["I"]))
            final = float(result["R"][-1])
            metrics[factor] = (peak, final)
            rows.append({
                "parameter": pname,
                "factor": factor,
                "value": base_value * factor,
                "R0": result["R0_basic"],
                "peak_infected": peak,
                "peak_day": peak_day,
                "final_recovered": final,
                "final_size_fraction": final / model.N,
            })
        indices[pname] = {
            "peak_infected": _elasticity(metrics[0.9][0], metrics[1.1][0], metrics[1.0][0], base_value),
            "final_recovered": _elasticity(metrics[0.9][1], metrics[1.1][1], metrics[1.0][1], base_value),
        }
    return pd.DataFrame(rows), indices


def save_sensitivity_results(df, indices, csv_path, summary_path):
    """Write the sensitivity CSV and a text summary ranking parameter influence."""
    os.makedirs(os.path.dirname(csv_path) or ".", exist_ok=True)
    df.to_csv(csv_path, index=False, float_format="%.6g")

    def rank_key(item):
        value = item[1]["peak_infected"]
        return -abs(value) if math.isfinite(value) else 0.0

    lines = ["Sensitivity analysis summary (SEIR model)", "=" * 60,
             "Perturbation factors: " + ", ".join(str(f) for f in SENSITIVITY_FACTORS), "",
             "Normalised sensitivity index S = (dY/Y) / (dp/p) from +/-10% perturbations:", ""]
    for pname, idx in sorted(indices.items(), key=rank_key):
        lines.append(f"  {pname:6s} peak infected S = {idx['peak_infected']:+.4f}   "
                     f"final recovered S = {idx['final_recovered']:+.4f}")
    lines.append("")
    lines.append("Parameters are ranked by absolute influence on the epidemic peak.")
    with open(summary_path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    logger.info("sensitivity results written to %s", csv_path)
    return csv_path, summary_path


# ------------------------------------------------------- prediction errors
def _metrics(predicted, actual):
    if predicted.size == 0:
        return {"MSE": float("nan"), "MAE": float("nan")}
    diff = predicted - actual
    return {"MSE": float(np.mean(diff ** 2)), "MAE": float(np.mean(np.abs(diff)))}


def compare_models(N, observed, split_ratio=0.8, models=("SI", "SIR", "SEIR")):
    """Fit each model on the first ``split_ratio`` of the data and compare errors.

    Returns
    -------
    dict
        Model name -> {"fit_days", "params", "in_sample", "out_of_sample"}
        where the error dictionaries map variable -> {"MSE", "MAE"}.
    """
    n_days = len(observed["I"]) - 1
    fit_days = min(max(2, int(round(split_ratio * n_days))), n_days - 1)
    results = {}
    for name in models:
        estimator = ParameterEstimator(N, observed, fit_days=fit_days)
        fit = estimator.fit(name)
        sim = estimator.simulate(name, fit["x"], days=n_days)
        in_sample, out_sample = {}, {}
        for var in MODEL_SPECS[name]["obs"]:
            predicted = sim[var]
            actual = estimator.observed[var]
            in_sample[var] = _metrics(predicted[1:fit_days + 1], actual[1:fit_days + 1])
            out_sample[var] = _metrics(predicted[fit_days + 1:], actual[fit_days + 1:])
        results[name] = {
            "fit_days": fit_days,
            "params": fit["params"],
            "in_sample": in_sample,
            "out_of_sample": out_sample,
        }
        logger.info("model %s: out-of-sample metrics %s", name, out_sample)
    return results


def save_model_comparison(results, path):
    """Write the prediction-error comparison table to ``path``."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    lines = ["Model prediction error comparison", "=" * 72,
             "Models are fitted on the first 80% of days and predict the full horizon.", ""]
    for name, res in results.items():
        lines.append(f"Model {name} (fit window days 0-{res['fit_days']})")
        for pname, value in res["params"].items():
            lines.append(f"  {pname} = {value:.6f}")
        for label in ("in_sample", "out_of_sample"):
            for var, met in res[label].items():
                lines.append(f"  {label:14s} {var}: MSE = {met['MSE']:.4g}, MAE = {met['MAE']:.4g}")
        lines.append("")
    if results:
        best = min(results, key=lambda n: results[n]["out_of_sample"].get(
            "I", {"MSE": float("inf")})["MSE"])
        lines.append(f"Conclusion: lowest out-of-sample MSE for infectious cases I: {best}.")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    logger.info("model comparison written to %s", path)
    return path


# -------------------------------------------------------- latent period
def simulate_latent_transmission(config, eps):
    """SEIR where exposed individuals transmit with relative infectiousness ``eps``.

    eps = 0 reproduces the standard model (no transmission in incubation);
    eps = 1 treats exposed individuals as fully infectious.
    Returns the daily arrays and the effective reproduction number
    R0_eff = beta*r*(eps/sigma + 1/gamma).
    """
    model = SEIRModel(_seir_config(config))
    if model.sigma <= 0:
        raise ValueError("latent-period comparison requires sigma > 0")
    beta_eff = model.beta * model.r
    sigma, gamma, N = model.sigma, model.gamma, float(model.N)

    def deriv(t, y):
        S, E, I, R = y
        new = beta_eff * S * (I + eps * E) / N
        return np.array([-new, new - sigma * E, sigma * E - gamma * I, gamma * I])

    traj = rk4_integrate(deriv, [model.S0, model.E0, model.I0, model.R0], model.days, model.dt)
    r0_eff = beta_eff * (eps / sigma + 1.0 / gamma)
    return {"S": traj[:, 0], "E": traj[:, 1], "I": traj[:, 2], "R": traj[:, 3],
            "time": np.arange(model.days + 1), "R0_eff": r0_eff, "N": N}


def run_latent_period_comparison(config=None, eps_values=(0.0, 0.5, 1.0)):
    """Compare epidemics with different incubation-period infectiousness."""
    rows = []
    for eps in eps_values:
        sim = simulate_latent_transmission(config, eps)
        peak_index = int(np.argmax(sim["I"]))
        rows.append({
            "relative_infectiousness_eps": eps,
            "description": "not infectious in incubation" if eps == 0
            else ("fully infectious in incubation" if eps == 1 else "partly infectious in incubation"),
            "R0_eff": sim["R0_eff"],
            "peak_infected": float(sim["I"][peak_index]),
            "peak_day": peak_index,
            "final_recovered": float(sim["R"][-1]),
            "total_infected": float(sim["N"] - sim["S"][-1]),
        })
    return rows


def save_latent_period_comparison(rows, path):
    """Write the latent-period comparison table to ``path``."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    lines = ["Latent-period (incubation) infectiousness comparison", "=" * 72, ""]
    for row in rows:
        lines.append(f"eps = {row['relative_infectiousness_eps']:.2f} ({row['description']})")
        lines.append(f"  R0_eff = {row['R0_eff']:.3f}")
        lines.append(f"  peak infectious = {row['peak_infected']:.1f} on day {row['peak_day']}")
        lines.append(f"  total infected = {row['total_infected']:.1f}")
        lines.append(f"  final recovered = {row['final_recovered']:.1f}")
        lines.append("")
    if len(rows) >= 2:
        base = rows[0]["total_infected"]
        full = rows[-1]["total_infected"]
        lines.append(f"Including incubation-period transmission changes the total infected by "
                     f"{full - base:+.1f} individuals (eps {rows[-1]['relative_infectiousness_eps']} "
                     f"vs eps {rows[0]['relative_infectiousness_eps']}).")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    logger.info("latent-period comparison written to %s", path)
    return path
