"""Prediction accuracy, model comparison, latent-period and sensitivity studies."""

import math
import os
from dataclasses import dataclass

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from reporting import write_lines

SENSITIVITY_PARAMETERS = {"SIR": ("beta", "gamma"), "SEIR": ("beta", "sigma", "gamma")}


@dataclass
class PredictionMetrics:
    """Error metrics of one model for one observed variable."""

    mse: float
    mae: float
    model_name: str = ""
    variable: str = ""


def compute_prediction_metrics(observed, predicted, model_name="", variable=""):
    """Mean squared error and mean absolute error between two series."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape or obs.size == 0:
        raise ValueError("observed and predicted series must be non-empty and equal in length")
    if not (np.all(np.isfinite(obs)) and np.all(np.isfinite(pred))):
        raise ValueError("series contain non-finite values")
    diff = pred - obs
    return PredictionMetrics(float(np.mean(diff ** 2)), float(np.mean(np.abs(diff))),
                             model_name, variable)


def simulate_fit(fit):
    """Simulate a fitted model over the observation window.

    Returns a dict with ``"infectious"`` and ``"recovered"`` arrays.
    """
    values = fit.values
    init = fit.initial_state
    if fit.model_name == "SIR":
        model = SIRModel({
            "N": fit.population, "beta": values["beta"], "gamma": values["gamma"],
            "S0": init["S0"], "I0": init["I0"], "R0": init["R0"],
            "days": fit.days, "dt": fit.fit_dt,
        })
        out = model.run_simulation()
        return {"infectious": out["I"], "recovered": out["R"]}
    model = SEIRModel({
        "N": fit.population, "beta": values["beta"], "sigma": values["sigma"],
        "gamma": values["gamma"], "S0": init["S0"], "E0": init["E0"],
        "I0": init["I0"], "R0": init["R0"], "days": fit.days, "dt": fit.fit_dt,
    })
    out = model.run_simulation()
    return {"infectious": out["I"], "recovered": out["R"]}


def compare_models(fits, daily):
    """Compute MSE and MAE of every fitted model for infectious and recovered series."""
    observed = {
        "infectious": daily["infectious"].to_numpy(dtype=float),
        "recovered": daily["recovered"].to_numpy(dtype=float),
    }
    rows = []
    for fit in fits:
        predicted = simulate_fit(fit)
        for variable in ("infectious", "recovered"):
            rows.append(compute_prediction_metrics(
                observed[variable], predicted[variable], fit.model_name, variable))
    return rows


def write_model_comparison(rows, path):
    """Write the in-sample prediction error table and return conclusion lines."""
    lines = [
        "Model comparison: prediction errors against Hubei data (in-sample)",
        "",
        f"{'model':<8}{'variable':<14}{'MSE':>18}{'MAE':>16}",
    ]
    for metric in rows:
        lines.append(f"{metric.model_name:<8}{metric.variable:<14}"
                     f"{metric.mse:>18.4f}{metric.mae:>16.4f}")
    conclusions = []
    for variable in ("infectious", "recovered"):
        subset = [m for m in rows if m.variable == variable]
        if not subset:
            continue
        best = min(subset, key=lambda m: m.mse)
        conclusions.append(
            f"Lowest MSE for {variable}: {best.model_name} "
            f"(MSE={best.mse:.4g}, MAE={best.mae:.4g})")
    lines += ["", "Conclusions:"] + conclusions
    write_lines(path, lines)
    return conclusions


def _summarise_seir(name, result, population):
    infectious = result["I"]
    peak_day = int(np.argmax(infectious))
    return {
        "scenario": name,
        "peak_infectious": float(infectious[peak_day]),
        "peak_day": peak_day,
        "peak_exposed": float(np.max(result["E"])),
        "total_infected": float(population - result["S"][-1]),
        "final_recovered": float(result["R"][-1]),
    }


def latent_period_comparison(seir_config, latent_infectiousness):
    """Compare SEIR runs without and with infectiousness during incubation."""
    rows = []
    scenarios = [
        ("without latent infectiousness", 0.0),
        ("with latent infectiousness", latent_infectiousness),
    ]
    for name, factor in scenarios:
        cfg = {**seir_config, "latent_infectiousness": factor}
        model = SEIRModel(cfg)
        rows.append(_summarise_seir(name, model.run_simulation(), model.N))
    return rows


def _percent_change(base, new):
    if base == 0:
        return float("nan")
    return (new - base) / base * 100.0


def write_latent_comparison(rows, latent_k, path):
    """Write the latent-period comparison file and return its lines."""
    base, latent = rows[0], rows[1]
    lines = [
        "Latent-period infectiousness comparison (SEIR, PRD parameters)",
        f"Relative infectiousness of exposed individuals k = {latent_k}",
        "",
        f"{'scenario':<34}{'peak I':>12}{'peak day':>10}{'peak E':>12}"
        f"{'total infected':>16}{'final R':>12}",
    ]
    for row in rows:
        lines.append(f"{row['scenario']:<34}{row['peak_infectious']:>12.4f}"
                     f"{row['peak_day']:>10d}{row['peak_exposed']:>12.4f}"
                     f"{row['total_infected']:>16.4f}{row['final_recovered']:>12.4f}")
    lines += [
        "",
        "Change when exposed individuals are infectious (relative to baseline):",
        f"  peak infectious: {_percent_change(base['peak_infectious'], latent['peak_infectious']):.2f} %",
        f"  total infected:  {_percent_change(base['total_infected'], latent['total_infected']):.2f} %",
        f"  final recovered: {_percent_change(base['final_recovered'], latent['final_recovered']):.2f} %",
    ]
    write_lines(path, lines)
    return lines


def _summarise_run(result, population, basic_reproduction):
    infectious = result["I"]
    return {
        "peak_infectious": float(np.max(infectious)),
        "total_infected": float(population - result["S"][-1]),
        "final_recovered": float(result["R"][-1]),
        "basic_reproduction_number": float(basic_reproduction),
    }


def _elasticity(low, base, high, ratio):
    """Central-difference elasticity of an output with respect to a parameter."""
    if base == 0:
        return float("nan")
    return (high - low) / base / (2.0 * ratio)


def run_sensitivity_analysis(params, ratio):
    """Perturb each parameter by +/- ratio and record the response of outputs.

    Returns
    -------
    (pandas.DataFrame, dict)
        Table of all runs and a mapping (model, parameter) -> (elasticity of
        peak infectious, elasticity of total infected).
    """
    if not 0 < ratio < 1:
        raise ValueError("perturbation ratio must lie in (0, 1)")
    rows = []
    elasticities = {}
    for model_name, names in SENSITIVITY_PARAMETERS.items():
        base_cfg = dict(params[model_name])
        model_cls = SIRModel if model_name == "SIR" else SEIRModel
        for name in names:
            outputs = {}
            for label, factor in (("low", 1.0 - ratio), ("base", 1.0), ("high", 1.0 + ratio)):
                cfg = dict(base_cfg)
                cfg[name] = base_cfg[name] * factor
                result = model_cls(cfg).run_simulation()
                basic = cfg["beta"] / cfg["gamma"]
                metrics = _summarise_run(result, base_cfg["N"], basic)
                outputs[label] = metrics
                rows.append({
                    "model": model_name,
                    "parameter": name,
                    "perturbation": round(factor - 1.0, 4),
                    "parameter_value": cfg[name],
                    "peak_infectious": metrics["peak_infectious"],
                    "total_infected": metrics["total_infected"],
                    "final_recovered": metrics["final_recovered"],
                    "basic_reproduction_number": metrics["basic_reproduction_number"],
                })
            el_peak = _elasticity(outputs["low"]["peak_infectious"],
                                  outputs["base"]["peak_infectious"],
                                  outputs["high"]["peak_infectious"], ratio)
            el_total = _elasticity(outputs["low"]["total_infected"],
                                   outputs["base"]["total_infected"],
                                   outputs["high"]["total_infected"], ratio)
            elasticities[(model_name, name)] = (el_peak, el_total)
    return pd.DataFrame(rows), elasticities


def write_sensitivity_outputs(df, elasticities, ratio, csv_path, summary_path):
    """Write the sensitivity CSV and summary text; return the summary lines."""
    os.makedirs(os.path.dirname(csv_path), exist_ok=True)
    df.to_csv(csv_path, index=False, float_format="%.6g")
    lines = [
        f"Sensitivity analysis (+/-{ratio * 100:.0f}% perturbation of each parameter)",
        "Elasticity = relative change of output / relative change of parameter",
        "",
    ]
    for (model_name, name), (el_peak, el_total) in elasticities.items():
        lines.append(f"{model_name} {name}: elasticity of peak infectious = {el_peak:.4f}; "
                     f"of total infected = {el_total:.4f}")
    for model_name, names in SENSITIVITY_PARAMETERS.items():
        ranked = [(name, elasticities[(model_name, name)][1]) for name in names]
        ranked = [item for item in ranked if not math.isnan(item[1])]
        if ranked:
            top = max(ranked, key=lambda item: abs(item[1]))
            lines.append(f"Most influential parameter for {model_name} total infected: {top[0]}")
    write_lines(summary_path, lines)
    return lines
