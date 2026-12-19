"""Model evaluation: sensitivity analysis, error metrics, model comparison,
latent-period study and the summary report."""

import logging
import os

import numpy as np
import pandas as pd

from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.seir_model import SEIRModel
from models.sir_model import DEFAULT_CONFIG as SIR_DEFAULTS
from models.sir_model import SIRModel
from parameter_estimation import simulate_seir_trajectory, simulate_sir_trajectory

logger = logging.getLogger(__name__)

SENSITIVITY_FACTORS = (0.8, 0.9, 1.0, 1.1, 1.2)


def compute_error_metrics(y_true, y_pred):
    """Mean squared error and mean absolute error between two series.

    Non-finite pairs are ignored.

    Returns:
        dict with keys "MSE" and "MAE".
    """
    t = np.asarray(y_true, dtype=float)
    p = np.asarray(y_pred, dtype=float)
    if t.shape != p.shape:
        raise ValueError(f"Shape mismatch: {t.shape} vs {p.shape}")
    mask = np.isfinite(t) & np.isfinite(p)
    if not mask.any():
        raise ValueError("No finite pairs available for error computation")
    diff = p[mask] - t[mask]
    return {"MSE": float(np.mean(diff ** 2)), "MAE": float(np.mean(np.abs(diff)))}


def _peak(series):
    """Return (peak value, peak index)."""
    idx = int(np.argmax(series))
    return float(series[idx]), idx


def _sir_summary(config):
    model = SIRModel(config)
    res = model.run_simulation()
    peak, day = _peak(res["I"])
    return {
        "peak_I": peak,
        "peak_day": day,
        "final_R": float(res["R"][-1]),
        "R0": float(model.basic_reproduction_number),
    }


def _seir_summary(config):
    model = SEIRModel(config)
    res = model.run_simulation()
    peak, day = _peak(res["I"])
    return {
        "peak_I": peak,
        "peak_day": day,
        "final_R": float(res["R"][-1]),
        "R0": float(res["R0_basic"]),
    }


def run_sensitivity_analysis(csv_path, summary_path):
    """Vary each key parameter by the sensitivity factors and record outcomes.

    The normalised sensitivity index is the relative change of the peak number
    of infectious individuals divided by the relative change of the parameter
    between the lowest and highest factor.

    Returns:
        the summary text (also written to summary_path).
    """
    specs = [
        ("SIR", SIR_DEFAULTS, ["beta", "gamma"], _sir_summary),
        ("SEIR", SEIR_DEFAULTS, ["beta", "sigma", "gamma", "r"], _seir_summary),
    ]
    rows = []
    lines = ["SENSITIVITY ANALYSIS SUMMARY", "===========================",
             f"Factors applied to each parameter: {SENSITIVITY_FACTORS}", ""]
    lo, hi = min(SENSITIVITY_FACTORS), max(SENSITIVITY_FACTORS)

    for name, base, params, summarize in specs:
        base_out = summarize(dict(base))
        lines.append(f"{name} model: baseline peak_I = {base_out['peak_I']:.4f}, "
                     f"final R = {base_out['final_R']:.4f}, R0 = {base_out['R0']:.4f}")
        for param in params:
            outputs = {}
            for factor in SENSITIVITY_FACTORS:
                cfg = dict(base)
                cfg[param] = base[param] * factor
                out = summarize(cfg)
                outputs[factor] = out
                pct = (100.0 * (out["peak_I"] - base_out["peak_I"]) / base_out["peak_I"]
                       if base_out["peak_I"] > 0 else float("nan"))
                rows.append({
                    "model": name, "parameter": param, "factor": factor,
                    "value": cfg[param], "peak_I": out["peak_I"],
                    "peak_day": out["peak_day"], "final_R": out["final_R"],
                    "R0": out["R0"], "peak_change_pct": pct,
                })
            rel_out = ((outputs[hi]["peak_I"] - outputs[lo]["peak_I"]) / base_out["peak_I"]
                       if base_out["peak_I"] > 0 else float("nan"))
            index = rel_out / (hi - lo) if hi != lo else float("nan")
            lines.append(f"  {param}: normalised sensitivity index on peak_I = {index:.4f}")
        lines.append("")

    df = pd.DataFrame(rows)
    os.makedirs(os.path.dirname(os.path.abspath(csv_path)), exist_ok=True)
    df.to_csv(csv_path, index=False)
    text = "\n".join(lines)
    os.makedirs(os.path.dirname(os.path.abspath(summary_path)), exist_ok=True)
    with open(summary_path, "w", encoding="utf-8") as handle:
        handle.write(text + "\n")
    return text


def compare_models(compartments, sir_fit, seir_fit, path):
    """Compare fitted SIR and SEIR predictions with the observed data.

    Returns:
        dict with keys "SIR", "SEIR" (each with MSE/MAE for I and R), "best"
        (model with lowest I-MSE), and "text" (the report body).
    """
    S, E = compartments["S"], compartments["E"]
    I, R = compartments["I"], compartments["R"]
    t = np.arange(len(I), dtype=float)
    results = {}

    sir_traj = simulate_sir_trajectory(
        sir_fit["beta"], sir_fit["gamma"], [S[0], I[0], R[0]], t
    )
    seir_traj = simulate_seir_trajectory(
        seir_fit["beta_times_r"], seir_fit["sigma"], seir_fit["gamma"],
        [S[0], E[0], I[0], R[0]], t,
    )
    lines = ["MODEL COMPARISON (prediction error against observed data)",
             "==========================================================", ""]
    if sir_traj is None:
        lines.append("SIR prediction could not be computed (integration failed)")
    else:
        results["SIR"] = {
            "I": compute_error_metrics(I, sir_traj[1]),
            "R": compute_error_metrics(R, sir_traj[2]),
        }
    if seir_traj is None:
        lines.append("SEIR prediction could not be computed (integration failed)")
    else:
        results["SEIR"] = {
            "I": compute_error_metrics(I, seir_traj[2]),
            "R": compute_error_metrics(R, seir_traj[3]),
        }

    for name, metrics in results.items():
        lines.append(f"{name}: I MSE = {metrics['I']['MSE']:.4e}, I MAE = {metrics['I']['MAE']:.4e}, "
                     f"R MSE = {metrics['R']['MSE']:.4e}, R MAE = {metrics['R']['MAE']:.4e}")
    best = None
    if results:
        best = min(results, key=lambda k: results[k]["I"]["MSE"])
        lines.append("")
        lines.append(f"Conclusion: {best} gives the lowest MSE for active cases (I).")
    text = "\n".join(lines) + "\n"
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    results["best"] = best
    results["text"] = text
    return results


def latent_period_comparison(path):
    """Compare SEIR outcomes with and without infectiousness during incubation.

    Returns:
        dict with keys False and True (outcome dicts) and "text".
    """
    outcomes = {}
    for flag in (False, True):
        cfg = dict(SEIR_DEFAULTS)
        cfg["exposed_infectious"] = flag
        model = SEIRModel(cfg)
        res = model.run_simulation()
        peak, day = _peak(res["I"])
        outcomes[flag] = {
            "peak_I": peak,
            "peak_day": day,
            "final_R": float(res["R"][-1]),
            "final_S": float(res["S"][-1]),
            "R0": float(res["R0_basic"]),
        }
    base, latent = outcomes[False], outcomes[True]
    pct = (100.0 * (latent["peak_I"] - base["peak_I"]) / base["peak_I"]
           if base["peak_I"] > 0 else float("nan"))
    lines = [
        "LATENT PERIOD INFECTIOUSNESS COMPARISON",
        "=======================================",
        "Scenario A: exposed individuals are NOT infectious",
        f"  R0 = {base['R0']:.4f}, peak infectious = {base['peak_I']:.2f} "
        f"at day {base['peak_day']}, final recovered = {base['final_R']:.2f}, "
        f"final susceptible = {base['final_S']:.2f}",
        "Scenario B: exposed individuals ARE infectious",
        f"  R0 = {latent['R0']:.4f}, peak infectious = {latent['peak_I']:.2f} "
        f"at day {latent['peak_day']}, final recovered = {latent['final_R']:.2f}, "
        f"final susceptible = {latent['final_S']:.2f}",
        f"Change in peak infectious: {pct:.2f}%",
        "",
    ]
    text = "\n".join(lines)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    outcomes["text"] = text
    return outcomes


def write_analysis_summary(path, sections):
    """Write the analysis report.

    Args:
        path: output file path.
        sections: list of (title, body_text) tuples.
    """
    parts = ["ANALYSIS SUMMARY REPORT", "=====================", ""]
    for index, (title, body) in enumerate(sections, start=1):
        parts.append(f"{index}. {title}")
        parts.append("-" * (len(title) + 4))
        parts.append(body.rstrip())
        parts.append("")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(parts) + "\n")
    logger.info("Analysis summary written to %s", path)
