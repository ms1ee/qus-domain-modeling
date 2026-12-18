"""Model evaluation: prediction errors, sensitivity, latent-period and isolation studies."""

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from settings import SEIR_CONFIG, SIR_CONFIG
from utils import check_result_consistency, write_lines

logger = logging.getLogger(__name__)

DEFAULT_FACTORS = (0.5, 0.8, 1.0, 1.2, 1.5)
SIR_SENSITIVITY_PARAMS = ("beta", "gamma")
SEIR_SENSITIVITY_PARAMS = ("beta", "sigma", "gamma", "r")
LATENT_INFECTIOUSNESS = (0.0, 0.5, 1.0)


def error_metrics(observed, predicted):
    """Return MSE, MAE and RMSE between two series (NaN-safe, truncated to common length)."""
    obs = np.asarray(observed, dtype=float).ravel()
    pred = np.asarray(predicted, dtype=float).ravel()
    n = min(obs.size, pred.size)
    obs, pred = obs[:n], pred[:n]
    mask = np.isfinite(obs) & np.isfinite(pred)
    if not mask.any():
        return {"MSE": float("nan"), "MAE": float("nan"), "RMSE": float("nan")}
    err = pred[mask] - obs[mask]
    mse = float(np.mean(err ** 2))
    return {"MSE": mse, "MAE": float(np.mean(np.abs(err))), "RMSE": float(np.sqrt(mse))}


def compare_models(observed_I, observed_R, fits):
    """Compare fitted models by prediction error on I(t) and R(t).

    Returns a list of row dictionaries (one per model).
    """
    rows = []
    for name, fit in fits.items():
        err_I = error_metrics(observed_I, fit["fitted_I"])
        if fit.get("fitted_R") is not None:
            err_R = error_metrics(observed_R, fit["fitted_R"])
        else:
            err_R = {"MSE": float("nan"), "MAE": float("nan")}
        rows.append({
            "model": name,
            "parameters": ", ".join(f"{k}={v:.5g}" for k, v in fit["parameters"].items()),
            "MSE_I": err_I["MSE"],
            "MAE_I": err_I["MAE"],
            "MSE_R": err_R["MSE"],
            "MAE_R": err_R["MAE"],
        })
    return rows


def write_model_comparison(rows, path):
    """Write the model comparison table and the best model by MSE on I(t)."""
    valid = [r for r in rows if np.isfinite(r["MSE_I"])]
    lines = ["Model prediction error comparison", "=" * 40,
             f"{'model':<8}{'MSE_I':>16}{'MAE_I':>14}{'MSE_R':>16}{'MAE_R':>14}  parameters"]
    for r in rows:
        lines.append(
            f"{r['model']:<8}{r['MSE_I']:>16.4f}{r['MAE_I']:>14.4f}"
            f"{r['MSE_R']:>16.4f}{r['MAE_R']:>14.4f}  {r['parameters']}"
        )
    lines.append("")
    if valid:
        best = min(valid, key=lambda r: r["MSE_I"])
        lines.append(f"Best model by MSE on infectious cases I(t): {best['model']}")
    lines.append("SI model has no recovered compartment, so R errors are not applicable (nan).")
    return write_lines(path, lines)


def _model_outcomes(model_name, cfg):
    """Run an SIR or SEIR model and return summary outcomes."""
    model = SIRModel(cfg) if model_name == "SIR" else SEIRModel(cfg)
    out = model.run_simulation()
    I, S, t = out["I"], out["S"], out["time"]
    return {
        "peak_infected": float(np.max(I)),
        "peak_day": float(t[int(np.argmax(I))]),
        "final_size": float(cfg["N"] - S[-1]),
        "R0": float(model.basic_reproduction_number()),
    }


def run_sensitivity_analysis(factors=DEFAULT_FACTORS):
    """Vary each parameter by the given multiplicative factors.

    Returns a DataFrame with one row per (model, parameter, factor).
    """
    rows = []
    specs = (("SIR", SIR_CONFIG, SIR_SENSITIVITY_PARAMS),
             ("SEIR", SEIR_CONFIG, SEIR_SENSITIVITY_PARAMS))
    for name, base, params in specs:
        for param in params:
            for factor in factors:
                cfg = dict(base)
                cfg[param] = base[param] * factor
                outcome = _model_outcomes(name, cfg)
                rows.append({"model": name, "parameter": param, "factor": factor,
                             "value": cfg[param], **outcome})
    return pd.DataFrame(rows)


def compute_sensitivity_indices(df):
    """Elasticity-type index: relative change of an outcome per relative parameter change.

    Central-difference form using the smallest and largest factors; the base
    point is the factor 1.0 row.
    """
    records = []
    lo, hi = float(df["factor"].min()), float(df["factor"].max())
    for (model, param), group in df.groupby(["model", "parameter"], sort=False):
        base = group[np.isclose(group["factor"], 1.0)].iloc[0]
        low = group[np.isclose(group["factor"], lo)].iloc[0]
        high = group[np.isclose(group["factor"], hi)].iloc[0]
        for outcome in ("peak_infected", "final_size", "R0"):
            y0 = float(base[outcome])
            if not np.isfinite(y0) or y0 == 0:
                index = float("nan")
            else:
                index = ((float(high[outcome]) - float(low[outcome])) / y0) / (hi - lo)
            records.append({"model": model, "parameter": param,
                            "outcome": outcome, "sensitivity_index": index})
    return pd.DataFrame(records)


def write_sensitivity_summary(indices, path):
    """Write the sensitivity indices and an interpretation to a text file."""
    lines = ["Sensitivity analysis summary", "=" * 40,
             "Index = relative change of outcome / relative change of parameter.",
             ""]
    for _, row in indices.iterrows():
        value = row["sensitivity_index"]
        if np.isnan(value):
            magnitude = "undefined"
        elif abs(value) >= 1.0:
            magnitude = "high"
        elif abs(value) >= 0.2:
            magnitude = "moderate"
        else:
            magnitude = "low"
        lines.append(f"{row['model']:<5} {row['parameter']:<8} {row['outcome']:<14} "
                     f"index={value:+.4f} ({magnitude})")
    return write_lines(path, lines)


def latent_period_comparison(eps_values=LATENT_INFECTIOUSNESS):
    """Compare SEIR outcomes with infectiousness during incubation (eps) varied.

    eps = 0 means exposed individuals are not infectious; eps = 1 means they
    are as infectious as symptomatic infected individuals.
    """
    rows = []
    for eps in eps_values:
        cfg = dict(SEIR_CONFIG)
        cfg["latent_infectiousness"] = float(eps)
        outcome = _model_outcomes("SEIR", cfg)
        label = "without incubation infectiousness" if eps == 0 else \
            f"with incubation infectiousness (eps={eps})"
        rows.append({"scenario": label, "eps": eps, **outcome})
    return pd.DataFrame(rows)


def write_latent_comparison(df, path):
    """Write the latent-period comparison table to a text file."""
    lines = ["Latent-period infectiousness comparison", "=" * 40]
    lines.append(f"{'scenario':<45}{'peak_I':>12}{'peak_day':>10}{'final_size':>13}{'R0':>10}")
    for _, row in df.iterrows():
        r0 = row["R0"]
        r0_text = f"{r0:.3f}" if np.isfinite(r0) else "inf"
        lines.append(f"{row['scenario']:<45}{row['peak_infected']:>12.1f}{row['peak_day']:>10.1f}"
                     f"{row['final_size']:>13.1f}{r0_text:>10}")
    base = df[df["eps"] == 0]
    other = df[df["eps"] > 0]
    if not base.empty and not other.empty:
        delta = float(other["final_size"].max() - base["final_size"].iloc[0])
        lines.append("")
        lines.append(f"Including incubation infectiousness raises the final epidemic size by up to {delta:.1f}.")
    return write_lines(path, lines)


def compare_isolation_effect(config, n_runs=3):
    """Run the spatial model with and without isolation and summarise the effect.

    Returns mean peak infected, mean total infected and mean peak isolated for
    both strategies over ``n_runs`` seeds.
    """
    summary = {}
    for label, overrides in (("with isolation", {}),
                             ("without isolation", {"v1": 0.0, "v2": 0.0})):
        peaks, totals, iso_peaks = [], [], []
        for k in range(n_runs):
            cfg = dict(config)
            cfg.update(overrides)
            cfg["seed"] = int(config["seed"]) + k
            cfg["record_frames"] = False
            model = SpatialBrownianModel(cfg)
            hist = model.run_simulation()
            peaks.append(float(np.max(hist["I"])))
            totals.append(float(config["num_individuals"] - hist["S"][-1]))
            iso_peaks.append(float(np.max(hist["isolated"])))
        summary[label] = {
            "mean_peak_infected": float(np.mean(peaks)),
            "mean_total_infected": float(np.mean(totals)),
            "mean_peak_isolated": float(np.mean(iso_peaks)),
        }
    return summary


def check_model_consistency(result, N, compartments):
    """Wrapper around utils.check_result_consistency returning issue list."""
    return check_result_consistency(result, N, compartments)


def write_text_report(path, sections):
    """Write a report made of (title, lines) sections."""
    lines = []
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(str(b) for b in body)
        lines.append("")
    return write_lines(Path(path), lines)
