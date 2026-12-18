"""Model prediction error, sensitivity and latent-period analyses."""

import logging
import math

import numpy as np
import pandas as pd
from scipy.integrate import odeint

from models.seir_model import SEIRModel
from models.sir_model import SIRModel

logger = logging.getLogger(__name__)


# ----------------------------------------------------------------------
# Error metrics
# ----------------------------------------------------------------------
def mse(observed, predicted):
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted must have the same shape")
    return float(np.mean((obs - pred) ** 2))


def mae(observed, predicted):
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted must have the same shape")
    return float(np.mean(np.abs(obs - pred)))


def compare_predictions(observed, predictions, index=None):
    """Compute MSE and MAE for every model and variable.

    Args:
        observed: dict variable -> observed array.
        predictions: dict model -> dict variable -> predicted array.
        index: optional slice selecting the evaluation window.

    Returns:
        DataFrame with columns model, variable, MSE, MAE.
    """
    rows = []
    for model, pred_vars in predictions.items():
        for var, pred in pred_vars.items():
            if var not in observed:
                continue
            obs_arr = np.asarray(observed[var], dtype=float)
            pred_arr = np.asarray(pred, dtype=float)
            if index is not None:
                obs_arr = obs_arr[index]
                pred_arr = pred_arr[index]
            rows.append({
                "model": model,
                "variable": var,
                "MSE": mse(obs_arr, pred_arr),
                "MAE": mae(obs_arr, pred_arr),
            })
    return pd.DataFrame(rows, columns=["model", "variable", "MSE", "MAE"])


def write_model_comparison(path, sections):
    """Write comparison tables.

    Args:
        path: output text file.
        sections: list of (title, DataFrame, conclusion_text) tuples.
    """
    lines = ["Model prediction accuracy comparison", "=" * 60]
    for title, table, conclusion in sections:
        lines.append(title)
        lines.append("-" * len(title))
        if table.empty:
            lines.append("  no comparable predictions")
        else:
            lines.append(table.to_string(index=False, float_format="%.4f"))
        if conclusion:
            lines.append(f"Conclusion: {conclusion}")
        lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    return path


def best_model_by_mse(table):
    """Return (model name, mean MSE) with the lowest average MSE, or None."""
    if table.empty:
        return None
    means = table.groupby("model")["MSE"].mean()
    name = means.idxmin()
    return str(name), float(means.loc[name])


# ----------------------------------------------------------------------
# Sensitivity analysis
# ----------------------------------------------------------------------
def sensitivity_analysis(sir_cfg, seir_cfg, levels):
    """Scale each transmission/progression parameter by `levels` and record
    the effect on the epidemic peak and final size.

    Returns:
        DataFrame with columns model, parameter, factor, value, peak_I,
        peak_day, final_R.
    """
    specs = [
        ("SIR", SIRModel, sir_cfg, ("beta", "gamma")),
        ("SEIR", SEIRModel, seir_cfg, ("beta", "sigma", "gamma")),
    ]
    rows = []
    for name, cls, base, params in specs:
        for param in params:
            for level in levels:
                cfg = dict(base)
                cfg[param] = float(base[param]) * float(level)
                res = cls(cfg).run_simulation()
                peak_idx = int(np.argmax(res["I"]))
                rows.append({
                    "model": name,
                    "parameter": param,
                    "factor": float(level),
                    "value": cfg[param],
                    "peak_I": float(res["I"][peak_idx]),
                    "peak_day": peak_idx,
                    "final_R": float(res["R"][-1]),
                })
    return pd.DataFrame(rows)


def sensitivity_elasticities(df, change):
    """Elasticity of peak_I and final_R with respect to each parameter,
    computed from the levels 1 - change and 1 + change."""
    out = []
    for (model, param), group in df.groupby(["model", "parameter"], sort=False):
        low = group[np.isclose(group["factor"], 1.0 - change)]
        high = group[np.isclose(group["factor"], 1.0 + change)]
        base = group[np.isclose(group["factor"], 1.0)]
        if low.empty or high.empty or base.empty:
            continue
        for metric in ("peak_I", "final_R"):
            base_val = float(base[metric].iloc[0])
            if base_val == 0:
                elasticity = float("nan")
            else:
                delta = float(high[metric].iloc[0]) - float(low[metric].iloc[0])
                elasticity = delta / base_val / (2.0 * change)
            out.append({"model": model, "parameter": param,
                        "metric": metric, "elasticity": elasticity})
    return pd.DataFrame(out, columns=["model", "parameter", "metric", "elasticity"])


def write_sensitivity_summary(path, df, elasticities):
    """Write a text summary of the sensitivity analysis."""
    lines = ["Sensitivity analysis summary", "=" * 60,
             f"Simulations performed: {len(df)}", ""]
    lines.append("Elasticities (relative change of output per relative change of input):")
    if elasticities.empty:
        lines.append("  none computed")
    else:
        lines.append(elasticities.to_string(index=False, float_format="%.4f"))
    lines.append("")
    if not elasticities.empty:
        peak = elasticities[elasticities["metric"] == "peak_I"]
        if not peak.empty:
            top = peak.loc[peak["elasticity"].abs().idxmax()]
            lines.append(
                f"Most influential parameter on epidemic peak: "
                f"{top['model']} {top['parameter']} "
                f"(elasticity {top['elasticity']:.3f})"
            )
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path


# ----------------------------------------------------------------------
# Latent-period infectiousness comparison
# ----------------------------------------------------------------------
def latent_period_comparison(n_pop, beta, sigma, gamma, e0, i0, r0, days):
    """Compare SEIR epidemics without and with infectiousness during the
    latent (exposed) period.

    The force of infection is beta * S * (I + c * E) / N, with c = 0
    (exposed people are not infectious) or c = 1 (fully infectious).
    """
    s0 = n_pop - e0 - i0 - r0
    if s0 <= 0:
        raise ValueError("population is too small for the initial state")
    t = np.arange(days + 1, dtype=float)
    cases = {"without_latent_infectiousness": 0.0,
             "with_latent_infectiousness": 1.0}
    results = {}
    for name, coeff in cases.items():
        def rhs(y, _t, c=coeff):
            s, e, i, _ = y
            infection = beta * s * (i + c * e) / n_pop
            return [-infection, infection - sigma * e,
                    sigma * e - gamma * i, gamma * i]

        sol = odeint(rhs, [s0, e0, i0, r0], t)
        peak_idx = int(np.argmax(sol[:, 2]))
        results[name] = {
            "peak_I": float(sol[peak_idx, 2]),
            "peak_day": peak_idx,
            "peak_E": float(np.max(sol[:, 1])),
            "final_size_fraction": float(sol[-1, 3] / n_pop),
        }
    return results


def write_latent_comparison(path, results, params):
    """Write the latent-period comparison file."""
    without = results["without_latent_infectiousness"]
    with_lat = results["with_latent_infectiousness"]
    lines = [
        "Infectiousness during the incubation (latent) period",
        "=" * 60,
        f"Parameters: beta={params['beta']}, sigma={params['sigma']}, "
        f"gamma={params['gamma']}, N={params['N']}",
        "",
    ]
    for name, res in results.items():
        lines.append(name)
        lines.append(f"  peak infectious count : {res['peak_I']:.2f}")
        lines.append(f"  peak day              : {res['peak_day']}")
        lines.append(f"  peak exposed count    : {res['peak_E']:.2f}")
        lines.append(f"  final epidemic size   : {res['final_size_fraction']:.4%}")
        lines.append("")
    if without["peak_I"] > 0:
        ratio = with_lat["peak_I"] / without["peak_I"]
        ratio_text = f"{ratio:.3f}" if math.isfinite(ratio) else "n/a"
        lines.append(f"Peak infectious ratio (with / without): {ratio_text}")
    lines.append(
        "Including infectiousness in the latent period raises the transmission "
        "pressure and therefore the epidemic peak and final size."
    )
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path
