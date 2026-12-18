"""Model evaluation: prediction errors, sensitivity, latent-period and isolation studies."""

import logging
import math
from pathlib import Path

import numpy as np
import pandas as pd

from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import fit_seir, fit_sir

logger = logging.getLogger(__name__)

ISOLATION_SCENARIOS = (
    ("no_isolation", 0.0),
    ("prd_isolation", 1e-6),
    ("strong_isolation", 1e-5),
)
SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")
SENSITIVITY_FACTORS = (0.8, 0.9, 1.0, 1.1, 1.2)
LATENT_SCENARIOS = (
    ("no_latent_infectiousness", 0.0),
    ("partial_latent_infectiousness", 0.5),
    ("full_latent_infectiousness", 1.0),
)


def scenario_label(beta, isolated):
    """Label used for spatial scenarios."""
    return f"beta_{beta:g}_{'isolation' if isolated else 'no_isolation'}"


def _write_text(path, lines):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(path)


# ------------------------------------------------------------ prediction error
def compute_errors(observed, predicted):
    """Return (MSE, MAE) between observed and predicted arrays."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted must have the same shape")
    if obs.size == 0:
        raise ValueError("Cannot compute errors on empty arrays")
    diff = pred - obs
    return float(np.mean(diff ** 2)), float(np.mean(np.abs(diff)))


def out_of_sample_comparison(daily, population, split_ratio=0.67, method="least_squares"):
    """Fit on the early part of the series and forecast the remainder.

    Compares SIR, SEIR and a persistence baseline by MSE and MAE on I and R.
    """
    n = len(daily)
    if n < 10:
        raise ValueError("At least 10 daily records are required for a train/test comparison")
    if not 0.3 <= split_ratio <= 0.9:
        raise ValueError(f"split_ratio must lie in [0.3, 0.9], got {split_ratio}")
    split = int(n * split_ratio)
    start = split - 1
    days = n - split
    E_all = daily["E"].to_numpy(float)
    I_all = daily["I"].to_numpy(float)
    R_all = daily["R"].to_numpy(float)
    sir_fit = fit_sir(I_all[:split], R_all[:split], population, method=method)
    seir_fit = fit_seir(E_all[:split], I_all[:split], R_all[:split], population, method=method)

    I0, R0, E0 = I_all[start], R_all[start], E_all[start]
    sir_pred = SIRModel({"N": population, "beta": sir_fit["beta"], "gamma": sir_fit["gamma"],
                         "I0": I0, "R0": R0, "days": days, "dt": 1.0}).run_simulation()
    seir_pred = SEIRModel({"N": population, "beta": seir_fit["beta"],
                           "sigma": seir_fit["sigma"], "gamma": seir_fit["gamma"], "r": 1.0,
                           "E0": E0, "I0": I0, "R0": R0, "days": days,
                           "dt": 1.0}).run_simulation()
    predictions = {
        "SIR": (sir_pred["I"][1:], sir_pred["R"][1:]),
        "SEIR": (seir_pred["I"][1:], seir_pred["R"][1:]),
        "Persistence": (np.full(days, I0), np.full(days, R0)),
    }
    obs_I = I_all[split:]
    obs_R = R_all[split:]
    errors = {}
    for name, (pred_I, pred_R) in predictions.items():
        i_mse, i_mae = compute_errors(obs_I, pred_I)
        r_mse, r_mae = compute_errors(obs_R, pred_R)
        errors[name] = {"I_MSE": i_mse, "I_MAE": i_mae, "R_MSE": r_mse, "R_MAE": r_mae}
    return {
        "split_index": split,
        "train_days": split,
        "test_days": days,
        "fits": {"SIR": sir_fit, "SEIR": seir_fit},
        "errors": errors,
    }


def write_model_comparison(comparison, path):
    """Write the prediction accuracy table and a conclusion to a text file."""
    errors = comparison["errors"]
    best = min(errors, key=lambda name: errors[name]["I_MAE"])
    lines = [
        "Model prediction error comparison (out-of-sample forecast)",
        "=" * 64,
        f"Training days: {comparison['train_days']}, test days: {comparison['test_days']}",
        "",
        f"{'Model':<12}{'I_MSE':>16}{'I_MAE':>16}{'R_MSE':>16}{'R_MAE':>16}",
    ]
    for name, e in errors.items():
        lines.append(f"{name:<12}{e['I_MSE']:>16.6g}{e['I_MAE']:>16.6g}"
                     f"{e['R_MSE']:>16.6g}{e['R_MAE']:>16.6g}")
    lines += [
        "",
        f"Conclusion: lowest infectious-count MAE is '{best}'.",
        "MSE and MAE are computed on the test window only (forecast accuracy).",
    ]
    return _write_text(path, lines)


# -------------------------------------------------------------- sensitivity
def seir_metrics(config):
    """Summary metrics of one SEIR run: R0, peak infectious, peak day, final size."""
    model = SEIRModel(config)
    res = model.run_simulation()
    infectious = res["I"]
    peak_day = int(np.argmax(infectious))
    return {
        "R0": float(res["R0_basic"]),
        "peak_I": float(infectious[peak_day]),
        "peak_day": peak_day,
        "final_size": float((model.N - res["S"][-1]) / model.N),
    }


def sensitivity_analysis(base, parameters=SENSITIVITY_PARAMETERS,
                         factors=SENSITIVITY_FACTORS):
    """One-at-a-time batch sensitivity analysis of the SEIR model."""
    rows = []
    for param in parameters:
        if param not in base:
            raise KeyError(f"Parameter '{param}' missing from base configuration")
        for factor in factors:
            cfg = dict(base)
            cfg[param] = base[param] * factor
            try:
                metrics = seir_metrics(cfg)
            except ValueError as exc:
                logger.warning("Sensitivity case %s x%.2f rejected: %s", param, factor, exc)
                continue
            rows.append({"parameter": param, "factor": factor, "value": cfg[param], **metrics})
    return pd.DataFrame(rows)


def summarize_sensitivity(df):
    """Elasticities of peak and final size with respect to each parameter.

    Elasticity = (relative change of output) / (relative change of parameter)
    estimated from the 0.9 and 1.1 factors around the base value.
    """
    summary = {}
    for param, group in df.groupby("parameter"):
        lo = group[np.isclose(group["factor"], 0.9)]
        hi = group[np.isclose(group["factor"], 1.1)]
        mid = group[np.isclose(group["factor"], 1.0)]
        if lo.empty or hi.empty or mid.empty:
            continue
        elasticity = {}
        for metric in ("peak_I", "final_size"):
            y0 = float(mid[metric].iloc[0])
            y_lo = float(lo[metric].iloc[0])
            y_hi = float(hi[metric].iloc[0])
            if y0 == 0 or not math.isfinite(y0):
                elasticity[metric] = float("nan")
            else:
                elasticity[metric] = ((y_hi - y_lo) / y0) / 0.2
        summary[param] = elasticity
    return dict(sorted(summary.items(),
                       key=lambda kv: abs(kv[1].get("final_size", 0.0))
                       if not math.isnan(kv[1].get("final_size", float("nan"))) else 0.0,
                       reverse=True))


def write_sensitivity_outputs(df, summary, csv_path, txt_path):
    """Save the batch results as CSV and the elasticity ranking as text."""
    Path(csv_path).parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(csv_path, index=False)
    lines = [
        "Sensitivity analysis summary (SEIR model, one-at-a-time, +/-10%)",
        "=" * 66,
        "Elasticity = relative change of output / relative change of parameter.",
        "",
        f"{'Parameter':<12}{'elasticity(peak_I)':>22}{'elasticity(final_size)':>26}",
    ]
    for param, el in summary.items():
        lines.append(f"{param:<12}{el['peak_I']:>22.4g}{el['final_size']:>26.4g}")
    if summary:
        most = next(iter(summary))
        lines += ["", f"Most influential parameter on final epidemic size: {most}"]
    return _write_text(txt_path, lines)


# ----------------------------------------------------------- latent period
def latent_period_comparison(base, scenarios=LATENT_SCENARIOS):
    """Compare SEIR outcomes with and without infectiousness during incubation."""
    rows = []
    for label, k in scenarios:
        cfg = {**base, "latent_transmission": k}
        rows.append({"scenario": label, "latent_transmission": k, **seir_metrics(cfg)})
    return rows


def write_latent_comparison(rows, path):
    """Write the latent-period comparison table to a text file."""
    lines = [
        "Infectiousness during the incubation (latent) period: SEIR comparison",
        "=" * 72,
        "latent_transmission = relative infectiousness of exposed individuals (0 = none).",
        "",
        f"{'Scenario':<30}{'k':>6}{'R0':>10}{'peak_I':>12}{'peak_day':>10}{'final_size':>13}",
    ]
    for row in rows:
        lines.append(f"{row['scenario']:<30}{row['latent_transmission']:>6.2f}"
                     f"{row['R0']:>10.4g}{row['peak_I']:>12.4g}{row['peak_day']:>10d}"
                     f"{row['final_size']:>13.4g}")
    if rows:
        base = rows[0]
        for row in rows[1:]:
            diff = row["final_size"] - base["final_size"]
            lines.append(f"Final size change vs. no latent infectiousness "
                         f"({row['scenario']}): {diff:+.4g}")
    return _write_text(path, lines)


# -------------------------------------------------------------- isolation
def run_isolation_scenarios(base):
    """Run the seven-state isolation model with no, PRD and strong isolation."""
    results = {}
    for label, q in ISOLATION_SCENARIOS:
        model = IsolationSEIRModel({**base, "q": q})
        model.solve_ode()
        peak = int(np.argmax(model.I))
        results[label] = {
            "time": model.time, "S": model.S, "E": model.E, "I": model.I,
            "Sq": model.Sq, "Eq": model.Eq, "H": model.H, "R": model.R,
            "q": q,
            "peak_I": float(model.I[peak]),
            "peak_day": peak,
            "isolated_peak": float(np.max(model.Sq + model.Eq)),
            "total_infected": float(model.N - model.S[-1] - model.Sq[-1]),
        }
    return results


# ---------------------------------------------------------------- spatial
def run_spatial_scenarios(base, betas=(0.04, 0.2)):
    """Spatial model with and without isolation for each transmission rate."""
    outputs = {}
    for beta in betas:
        for isolated in (False, True):
            cfg = {**base, "beta": beta}
            if not isolated:
                cfg["v1"] = 0.0
                cfg["v2"] = 0.0
            model = SpatialBrownianModel(cfg)
            res = model.run_simulation()
            n_total = len(model.individuals)
            outputs[scenario_label(beta, isolated)] = {
                "result": res,
                "beta": beta,
                "isolated": isolated,
                "total_infected": float(n_total - res["S"][-1]),
                "peak_I": float(res["I"].max()),
                "peak_day": int(np.argmax(res["I"])),
                "peak_isolated": float(res["isolated"].max()),
                "final_R": float(res["R"][-1]),
            }
    return outputs


def write_spatial_effect(outputs, path):
    """Quantify the inhibition effect of isolation on the spatial epidemic."""
    lines = [
        "Inhibition effect of isolation in the spatial Brownian model",
        "=" * 66,
        f"{'Scenario':<30}{'total_infected':>16}{'peak_I':>10}{'peak_day':>10}"
        f"{'peak_isolated':>15}",
    ]
    for label, out in outputs.items():
        lines.append(f"{label:<30}{out['total_infected']:>16.0f}{out['peak_I']:>10.0f}"
                     f"{out['peak_day']:>10d}{out['peak_isolated']:>15.0f}")
    betas = sorted({out["beta"] for out in outputs.values()})
    lines.append("")
    for beta in betas:
        no_iso = outputs.get(scenario_label(beta, False))
        iso = outputs.get(scenario_label(beta, True))
        if no_iso and iso and no_iso["total_infected"] > 0:
            reduction = 1.0 - iso["total_infected"] / no_iso["total_infected"]
            lines.append(f"beta={beta:g}: isolation reduces total infections by "
                         f"{reduction:.1%}")
    return _write_text(path, lines)
