"""Sensitivity analysis, prediction-error comparison, latent-period study and
spatial isolation strategy analysis."""

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import fit_as_dict

logger = logging.getLogger(__name__)

SENSITIVITY_FACTORS = (0.8, 1.0, 1.2)

MODEL_SPECS = {
    "SIR": {"class": SIRModel, "params": ["beta", "gamma"]},
    "SEIR": {"class": SEIRModel, "params": ["beta", "sigma", "gamma", "r"]},
}


def _write_text(path, lines):
    """Write text lines to ``path``, creating directories as needed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path


def _peak_metrics(result, population):
    """Peak infectious count, its day, and the final removed count."""
    infected = result["I"]
    idx = int(np.argmax(infected))
    return {
        "peak_I": float(infected[idx]),
        "peak_day": int(result["time"][idx]),
        "final_R": float(result["R"][-1]),
        "final_size_fraction": float(result["R"][-1] / population),
    }


def run_sensitivity_analysis(base_configs, factors, csv_path, summary_path):
    """One-at-a-time sensitivity of peak infection to each parameter.

    Args:
        base_configs: {"SIR": config, "SEIR": config} base parameter sets.
        factors: multiplicative factors applied to each parameter (must
            include 1.0 and the lowest and highest factors used for indices).
        csv_path: destination CSV file (results/sensitivity_analysis.csv).
        summary_path: destination summary text file.

    Returns:
        (DataFrame of all runs, DataFrame of sensitivity indices)
    """
    rows = []
    for model_name, spec in MODEL_SPECS.items():
        base = dict(base_configs[model_name])
        population = float(base["N"])
        for param in spec["params"]:
            base_value = float(base[param])
            for factor in factors:
                cfg = dict(base)
                cfg[param] = base_value * factor
                model = spec["class"](cfg)
                metrics = _peak_metrics(model.run_simulation(), population)
                rows.append({
                    "model": model_name,
                    "parameter": param,
                    "factor": factor,
                    "value": cfg[param],
                    **metrics,
                    "R0": model.basic_reproduction_number,
                })
    table = pd.DataFrame(rows)
    csv_path = Path(csv_path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(csv_path, index=False)

    low, high = min(factors), max(factors)
    index_rows = []
    for (model_name, param), group in table.groupby(["model", "parameter"], sort=False):
        y_low = group.loc[np.isclose(group["factor"], low), "peak_I"].iloc[0]
        y_high = group.loc[np.isclose(group["factor"], high), "peak_I"].iloc[0]
        y_base = group.loc[np.isclose(group["factor"], 1.0), "peak_I"].iloc[0]
        relative_change = (y_high - y_low) / y_base if y_base else 0.0
        relative_param = high - low
        index_rows.append({
            "model": model_name,
            "parameter": param,
            "sensitivity_index": relative_change / relative_param,
            "abs_index": abs(relative_change / relative_param),
        })
    indices = pd.DataFrame(index_rows).sort_values("abs_index", ascending=False)

    lines = [
        "Sensitivity analysis summary",
        "============================",
        "Metric: peak number of infectious individuals.",
        f"Perturbation factors: {', '.join(str(f) for f in factors)}",
        "Index = (relative change of peak I) / (relative change of parameter).",
        "",
        "Ranking by absolute sensitivity index:",
    ]
    for rank, row in enumerate(indices.itertuples(index=False), start=1):
        lines.append(
            f"{rank}. {row.model} {row.parameter}: index = {row.sensitivity_index:.4f}"
        )
    _write_text(summary_path, lines)
    logger.info("sensitivity analysis written to %s", csv_path)
    return table, indices


def error_metrics(observed, predicted):
    """Return (MSE, MAE, RMSE) between two equally long arrays."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    mask = np.isfinite(obs) & np.isfinite(pred)
    if not np.any(mask):
        return float("nan"), float("nan"), float("nan")
    err = pred[mask] - obs[mask]
    mse = float(np.mean(err ** 2))
    return mse, float(np.mean(np.abs(err))), float(np.sqrt(mse))


def _predict_sir(fit, compartments, population):
    """Simulate the fitted SIR model from the first observed day."""
    params = fit_as_dict(fit)
    i0 = float(compartments["I"].iloc[0])
    r0 = float(compartments["R"].iloc[0])
    cfg = {
        "N": population,
        "beta": params["beta"],
        "gamma": max(params["gamma"], 1e-6),
        "I0": i0,
        "R0": r0,
        "S0": population - i0 - r0,
        "days": len(compartments) - 1,
        "dt": 0.1,
    }
    return SIRModel(cfg).run_simulation()


def _predict_seir(fit, compartments, population):
    """Simulate the fitted SEIR model (r = 1 so that beta is effective)."""
    params = fit_as_dict(fit)
    e0 = float(compartments["E"].iloc[0])
    i0 = float(compartments["I"].iloc[0])
    r0 = float(compartments["R"].iloc[0])
    cfg = {
        "N": population,
        "beta": params["beta"],
        "sigma": max(params["sigma"], 1e-6),
        "gamma": max(params["gamma"], 1e-6),
        "r": 1.0,
        "E0": e0,
        "I0": i0,
        "R0": r0,
        "S0": population - e0 - i0 - r0,
        "days": len(compartments) - 1,
        "dt": 0.1,
    }
    return SEIRModel(cfg).run_simulation()


def compare_models(compartments, population, estimates, output_path):
    """Compare in-sample prediction accuracy of SIR, SEIR and a persistence baseline.

    Targets are the observed I and R series. The persistence baseline predicts
    each day with the previous day's observation.

    Returns:
        dict with "table" (DataFrame) and "best_model_I" (model name by MSE).
    """
    if len(compartments) < 3:
        raise ValueError("at least 3 observations are required for model comparison")
    observed = {key: compartments[key].to_numpy(dtype=float) for key in ("I", "R")}
    predictions = {
        "SIR": _predict_sir(estimates["SIR"], compartments, population),
        "SEIR": _predict_seir(estimates["SEIR"], compartments, population),
    }
    series = {
        name: {"I": pred["I"], "R": pred["R"]} for name, pred in predictions.items()
    }
    series["Persistence baseline"] = {
        key: np.concatenate([[observed[key][0]], observed[key][:-1]])
        for key in ("I", "R")
    }

    rows = []
    for model_name, pred in series.items():
        for variable in ("I", "R"):
            mse, mae, rmse = error_metrics(observed[variable], pred[variable])
            rows.append({"model": model_name, "variable": variable,
                         "MSE": mse, "MAE": mae, "RMSE": rmse})
    table = pd.DataFrame(rows)

    i_rows = table[table["variable"] == "I"].dropna(subset=["MSE"])
    best = str(i_rows.sort_values("MSE").iloc[0]["model"]) if not i_rows.empty else "n/a"

    lines = [
        "Model prediction accuracy (in-sample, observed Hubei data)",
        "==========================================================",
        "MSE and MAE are computed against observed active infectious (I) and",
        "removed (R) counts; the exposed series E is not observed directly.",
        "",
        table.to_string(index=False, float_format=lambda v: f"{v:.4g}"),
        "",
        f"Best model for I by MSE: {best}",
    ]
    _write_text(output_path, lines)
    return {"table": table, "best_model_I": best}


def run_latent_period_comparison(base_config, epsilons, output_path):
    """Compare SEIR models with and without transmission during incubation.

    Args:
        base_config: SEIR configuration dict.
        epsilons: latent infectiousness values (0 means no infectiousness).
        output_path: destination text file.

    Returns:
        DataFrame with one row per epsilon.
    """
    population = float(base_config["N"])
    rows = []
    for eps in epsilons:
        cfg = dict(base_config)
        cfg["latent_infectiousness"] = float(eps)
        model = SEIRModel(cfg)
        result = model.run_simulation()
        metrics = _peak_metrics(result, population)
        rows.append({
            "latent_infectiousness": float(eps),
            "label": "without latent infectiousness" if eps == 0 else "with latent infectiousness",
            "peak_I": metrics["peak_I"],
            "peak_day": metrics["peak_day"],
            "final_attack_rate": float((population - result["S"][-1]) / population),
            "R0_basic": model.basic_reproduction_number,
        })
    table = pd.DataFrame(rows)
    baseline = table.iloc[0]
    lines = [
        "Latent (incubation) period infectiousness comparison",
        "====================================================",
        "Exposed individuals transmit with weight epsilon in the force of infection.",
        "",
        table.to_string(index=False, float_format=lambda v: f"{v:.4g}"),
        "",
    ]
    for row in table.iloc[1:].itertuples(index=False):
        lines.append(
            f"epsilon={row.latent_infectiousness:g}: peak I changes by "
            f"{(row.peak_I - baseline['peak_I']):+.1f} persons and final attack "
            f"rate by {(row.final_attack_rate - baseline['final_attack_rate']):+.4f} "
            "relative to the model without latent infectiousness."
        )
    _write_text(output_path, lines)
    return table


def run_spatial_isolation_analysis(base_config, strategies, seeds, output_path=None):
    """Compare isolation strategies in the spatial model over several seeds.

    Args:
        base_config: spatial model configuration (without strategy keys).
        strategies: list of dicts with keys name, v1, v2.
        seeds: iterable of random seeds (results are averaged).
        output_path: optional text file destination.

    Returns:
        DataFrame with one row per strategy.
    """
    population = int(base_config["num_individuals"])
    rows = []
    for strategy in strategies:
        peaks, peak_days, attacks, iso_peaks = [], [], [], []
        for seed in seeds:
            cfg = dict(base_config)
            cfg.update({"v1": strategy["v1"], "v2": strategy["v2"], "seed": seed})
            result = SpatialBrownianModel(cfg).run_simulation()
            idx = int(np.argmax(result["I"]))
            peaks.append(float(result["I"][idx]))
            peak_days.append(float(result["time"][idx]))
            attacks.append(float((population - result["S"][-1]) / population))
            iso_peaks.append(float(result["isolated"].max()))
        rows.append({
            "strategy": strategy["name"],
            "v1": strategy["v1"],
            "v2": strategy["v2"],
            "mean_peak_I": float(np.mean(peaks)),
            "mean_peak_day": float(np.mean(peak_days)),
            "mean_attack_rate": float(np.mean(attacks)),
            "mean_peak_isolated": float(np.mean(iso_peaks)),
        })
    table = pd.DataFrame(rows)
    if output_path is not None:
        lines = [
            "Spatial isolation strategy comparison",
            "=====================================",
            f"Seeds averaged: {', '.join(str(s) for s in seeds)}",
            "",
            table.to_string(index=False, float_format=lambda v: f"{v:.4g}"),
        ]
        _write_text(output_path, lines)
    return table
