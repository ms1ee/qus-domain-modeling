"""Model evaluation: sensitivity analysis, prediction error metrics and latent-period comparison."""

import logging

import numpy as np
import pandas as pd

import io_utils
from models.seir_model import SEIRModel
from parameter_estimation import initial_state, simulate_seir, simulate_si, simulate_sir

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")
SENSITIVITY_FACTORS = (0.8, 0.9, 1.0, 1.1, 1.2)
LATENT_SCENARIOS = (("no_latent_infectiousness", 0.0), ("latent_infectiousness_0.5", 0.5),
                    ("latent_infectiousness_1.0", 1.0))


def _seir_outputs(config):
    """Run SEIR with ``config`` and return summary metrics."""
    model = SEIRModel(config)
    result = model.run_simulation()
    infected = result["I"]
    return {
        "R0_basic": result["R0_basic"],
        "peak_I": float(infected.max()),
        "peak_day": int(np.argmax(infected)),
        "final_size": float(result["R"][-1]),
        "total_infected": float(model.N - result["S"][-1]),
    }


def sensitivity_analysis(base_config, factors=SENSITIVITY_FACTORS,
                         parameters=SENSITIVITY_PARAMETERS):
    """Scale each parameter by the given factors and record the effect on SEIR outputs."""
    rows = [dict(parameter="baseline", factor=1.0, value=np.nan, **_seir_outputs(base_config))]
    for name in parameters:
        if name not in base_config:
            logger.warning("Sensitivity parameter %s not in configuration; skipped", name)
            continue
        for factor in factors:
            cfg = dict(base_config)
            cfg[name] = base_config[name] * factor
            rows.append(dict(parameter=name, factor=factor, value=cfg[name],
                             **_seir_outputs(cfg)))
    return pd.DataFrame(rows)


def summarize_sensitivity(df):
    """Elasticity of the peak infected count with respect to each parameter."""
    base = df[df["parameter"] == "baseline"].iloc[0]
    elasticities = {}
    for name in [p for p in df["parameter"].unique() if p != "baseline"]:
        sub = df[df["parameter"] == name]
        low = sub.loc[sub["factor"].idxmin()]
        high = sub.loc[sub["factor"].idxmax()]
        span = float(high["factor"] - low["factor"])
        if base["peak_I"] == 0 or span == 0:
            elasticities[name] = float("nan")
            continue
        rel_change = (high["peak_I"] - low["peak_I"]) / base["peak_I"]
        elasticities[name] = float(rel_change / span)
    return elasticities


def write_sensitivity_csv(df, path):
    """Save the sensitivity table as CSV."""
    io_utils.ensure_parent_dir(path)
    df.to_csv(path, index=False)
    return path


def write_sensitivity_summary(path, df, elasticities):
    """Write a human-readable sensitivity summary."""
    lines = ["Sensitivity analysis summary (SEIR model)", ""]
    lines.append("Elasticity of peak infected count (relative change per relative parameter change):")
    for name, value in sorted(elasticities.items(), key=lambda kv: -abs(kv[1]) if np.isfinite(kv[1]) else 0):
        lines.append(f"  {name}: {value:.4f}")
    base = df[df["parameter"] == "baseline"].iloc[0]
    lines.append("")
    lines.append(f"Baseline: R0={base['R0_basic']:.4f}, peak I={base['peak_I']:.2f} "
                 f"on day {int(base['peak_day'])}, final size={base['final_size']:.2f}")
    if elasticities:
        most = max((k for k in elasticities if np.isfinite(elasticities[k])),
                   key=lambda k: abs(elasticities[k]), default=None)
        if most is not None:
            lines.append(f"Most influential parameter: {most}")
    return io_utils.write_lines(path, lines)


def compare_predictions(series, estimates, population):
    """Compare model predictions with observations using MSE and MAE."""
    i_obs = series["I"].to_numpy(dtype=float)
    r_obs = series["R"].to_numpy(dtype=float)
    e_obs = series["E"].to_numpy(dtype=float)
    days = len(i_obs) - 1
    e0, i0, r0 = initial_state(series)
    rows = []

    def add(model, variable, observed, predicted):
        diff = np.asarray(predicted, dtype=float) - observed
        rows.append({
            "model": model,
            "variable": variable,
            "MSE": float(np.mean(diff ** 2)),
            "MAE": float(np.mean(np.abs(diff))),
        })

    est = estimates.get("SI", {})
    if "params" in est:
        _, i_pred = simulate_si(est["params"]["beta"], population, i0, days)
        add("SI", "I", i_obs, i_pred)
    est = estimates.get("SIR", {})
    if "params" in est:
        _, i_pred, r_pred = simulate_sir(est["params"]["beta"], est["params"]["gamma"],
                                         population, i0, r0, days)
        add("SIR", "I", i_obs, i_pred)
        add("SIR", "R", r_obs, r_pred)
    est = estimates.get("SEIR", {})
    if "params" in est:
        _, e_pred, i_pred, r_pred = simulate_seir(
            est["params"]["beta"], est["params"]["sigma"], est["params"]["gamma"],
            population, e0, i0, r0, days)
        add("SEIR", "E", e_obs, e_pred)
        add("SEIR", "I", i_obs, i_pred)
        add("SEIR", "R", r_obs, r_pred)
    return pd.DataFrame(rows, columns=["model", "variable", "MSE", "MAE"])


def write_model_comparison(path, df):
    """Write the prediction error table and the conclusion to a text file."""
    lines = ["Model prediction error comparison", "",
             df.to_string(index=False, float_format=lambda v: f"{v:.4f}"), ""]
    infected = df[df["variable"] == "I"].sort_values("MSE")
    if not infected.empty:
        best = infected.iloc[0]
        lines.append(f"Best model for infectious series I (lowest MSE): {best['model']} "
                     f"(MSE={best['MSE']:.4f}, MAE={best['MAE']:.4f})")
    else:
        lines.append("No model could be evaluated.")
    return io_utils.write_lines(path, lines)


def latent_period_comparison(base_config):
    """Compare SEIR runs with different infectiousness during the incubation period."""
    rows = []
    for label, eps in LATENT_SCENARIOS:
        cfg = dict(base_config)
        cfg["latent_infectiousness"] = eps
        metrics = _seir_outputs(cfg)
        rows.append(dict(scenario=label, latent_infectiousness=eps, **metrics))
    return pd.DataFrame(rows)


def write_latent_period_comparison(path, df):
    """Write the latent-period comparison table."""
    lines = ["Latent (incubation) period infectiousness comparison (SEIR model)", "",
             df.to_string(index=False, float_format=lambda v: f"{v:.4f}"), ""]
    base = df.iloc[0]
    for _, row in df.iloc[1:].iterrows():
        lines.append(f"{row['scenario']}: peak I change {row['peak_I'] - base['peak_I']:+.2f}, "
                     f"total infected change {row['total_infected'] - base['total_infected']:+.2f}")
    return io_utils.write_lines(path, lines)
