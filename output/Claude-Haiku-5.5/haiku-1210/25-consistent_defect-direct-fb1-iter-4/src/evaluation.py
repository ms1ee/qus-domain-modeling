"""Model evaluation: sensitivity analysis, prediction-error comparison,
latent-period comparison, conservation checks and report writing."""

import logging
import os
from datetime import datetime

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from parameter_estimation import fit_seir, fit_sir, simulate_seir, simulate_sir

logger = logging.getLogger(__name__)


def write_lines(path, lines):
    """Write a list of text lines to ``path``, creating parent directories."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return path


# ----------------------------------------------------------------- sensitivity
def seir_metrics(config):
    """Summary metrics of one SEIR run: R0, peak infections, peak day, attack rate."""
    model = SEIRModel(config)
    res = model.run_simulation()
    infected = res["I"]
    peak_idx = int(np.argmax(infected))
    return {
        "R0_basic": float(res["R0_basic"]),
        "peak_infected": float(infected[peak_idx]),
        "peak_day": float(res["time"][peak_idx]),
        "final_recovered": float(res["R"][-1]),
        "attack_rate": float((model.N - res["S"][-1]) / model.N),
    }


def sensitivity_analysis(base_config, parameters, factors, csv_path, summary_path):
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each parameter is multiplied by each factor; results are written to a CSV
    and the elasticity of the attack rate is summarised in a text file.
    """
    base = seir_metrics(base_config)
    rows = []
    for name in parameters:
        base_value = float(base_config[name])
        for factor in factors:
            cfg = dict(base_config)
            cfg[name] = base_value * factor
            rows.append({"parameter": name, "factor": factor, "value": cfg[name],
                         **seir_metrics(cfg)})
    df = pd.DataFrame(rows)
    os.makedirs(os.path.dirname(os.path.abspath(csv_path)), exist_ok=True)
    df.to_csv(csv_path, index=False, float_format="%.6g")

    lines = [
        "Sensitivity analysis of the SEIR model",
        "=" * 40,
        f"Baseline: R0_basic={base['R0_basic']:.4f}, peak_infected={base['peak_infected']:.1f}, "
        f"peak_day={base['peak_day']:.0f}, attack_rate={base['attack_rate']:.4f}",
        "",
        "Elasticity = relative change of attack rate / relative change of parameter",
        "",
    ]
    ranking = []
    for name in parameters:
        sub = df[(df["parameter"] == name) & (df["factor"] != 1.0)]
        elasticities = []
        for _, row in sub.iterrows():
            if base["attack_rate"] > 0:
                rel = (row["attack_rate"] - base["attack_rate"]) / base["attack_rate"]
            else:
                rel = 0.0
            elasticities.append(rel / (row["factor"] - 1.0))
        elasticity = float(np.mean(elasticities)) if elasticities else 0.0
        ranking.append((abs(elasticity), name, elasticity))
        lines.append(f"{name}: mean elasticity of attack rate = {elasticity:.4f}")
        for _, row in sub.iterrows():
            lines.append(
                f"    factor {row['factor']:.2f}: value={row['value']:.6g}, "
                f"R0_basic={row['R0_basic']:.4f}, peak_infected={row['peak_infected']:.1f}, "
                f"attack_rate={row['attack_rate']:.4f}"
            )
    ranking.sort(reverse=True)
    lines.append("")
    lines.append("Ranking by absolute elasticity (most influential first):")
    for rank, (_, name, elasticity) in enumerate(ranking, start=1):
        lines.append(f"  {rank}. {name} (elasticity {elasticity:.4f})")
    write_lines(summary_path, lines)
    return df


# ------------------------------------------------------------- latent period
def latent_period_comparison(base_config, path):
    """Compare SEIR outcomes with and without infectiousness during incubation."""
    scenarios = [
        ("Without infectiousness in incubation (E non-infectious)", 0.0),
        ("Partial infectiousness in incubation (E at 50%)", 0.5),
        ("With infectiousness in incubation (E as infectious as I)", 1.0),
    ]
    results = []
    for label, value in scenarios:
        cfg = dict(base_config)
        cfg["latent_infectivity"] = value
        results.append((label, value, seir_metrics(cfg)))
    base = results[0][2]
    lines = [
        "Latent-period (incubation) infectiousness comparison",
        "=" * 52,
        "Model: SEIR with contact rate r, transmission beta, incubation rate sigma, recovery gamma.",
        "",
    ]
    for label, value, m in results:
        lines.append(label)
        lines.append(f"  latent_infectivity = {value}")
        lines.append(f"  R0_basic           = {m['R0_basic']:.4f}")
        lines.append(f"  peak infectious    = {m['peak_infected']:.1f} at day {m['peak_day']:.0f}")
        lines.append(f"  final recovered    = {m['final_recovered']:.1f}")
        lines.append(f"  attack rate        = {m['attack_rate']:.4f}")
        if base["peak_infected"] > 0:
            lines.append(
                f"  change in peak vs no-latent-infectiousness: "
                f"{(m['peak_infected'] / base['peak_infected'] - 1.0) * 100:+.2f}%"
            )
        lines.append(f"  change in attack rate: {(m['attack_rate'] - base['attack_rate']) * 100:+.2f} percentage points")
        lines.append("")
    write_lines(path, lines)
    return results


# --------------------------------------------------------- prediction errors
def _errors(observed, predicted):
    diff = np.asarray(observed, dtype=float) - np.asarray(predicted, dtype=float)
    return float(np.mean(diff ** 2)), float(np.mean(np.abs(diff)))


def build_predictions(I_obs, R_obs, sir_fit, seir_fit):
    """Collect in-sample predictions of the fitted models plus a persistence baseline."""
    I_obs = np.asarray(I_obs, dtype=float)
    R_obs = np.asarray(R_obs, dtype=float)
    I_persist = np.concatenate([[I_obs[0]], I_obs[:-1]])
    R_persist = np.concatenate([[R_obs[0]], R_obs[:-1]])
    return {
        "SIR (fitted)": (sir_fit["I_pred"], sir_fit["R_pred"]),
        "SEIR (fitted)": (seir_fit["I_pred"], seir_fit["R_pred"]),
        "Persistence baseline": (I_persist, R_persist),
    }


def prediction_error_table(I_obs, R_obs, predictions):
    """Return a list of dicts with MSE and MAE for I and R per model."""
    rows = []
    for name, (I_pred, R_pred) in predictions.items():
        mse_I, mae_I = _errors(I_obs, I_pred)
        mse_R, mae_R = _errors(R_obs, R_pred)
        rows.append({"model": name, "mse_I": mse_I, "mae_I": mae_I,
                     "mse_R": mse_R, "mae_R": mae_R,
                     "score": mse_I + mse_R})
    return rows


def format_error_table(title, rows):
    """Format an error table as text lines (best model is the lowest combined MSE)."""
    lines = [title, "-" * len(title),
             f"{'model':<24}{'MSE(I)':>14}{'MAE(I)':>14}{'MSE(R)':>16}{'MAE(R)':>14}"]
    for row in rows:
        lines.append(
            f"{row['model']:<24}{row['mse_I']:>14.4g}{row['mae_I']:>14.4g}"
            f"{row['mse_R']:>16.4g}{row['mae_R']:>14.4g}"
        )
    if rows:
        best = min(rows, key=lambda r: r["score"])
        lines.append(f"Best model by combined MSE: {best['model']}")
    return lines


def holdout_evaluation(I_obs, R_obs, E_obs, N, horizon):
    """Fit on all but the last ``horizon`` days and predict those days.

    Returns ``(predictions, truth)`` where ``predictions`` maps model name to
    (I, R) tail predictions and ``truth`` is the observed (I, R) tail.
    """
    I_obs = np.asarray(I_obs, dtype=float)
    R_obs = np.asarray(R_obs, dtype=float)
    E_obs = np.asarray(E_obs, dtype=float)
    n = I_obs.size
    train = n - int(horizon)
    if horizon < 1 or train < 5:
        raise ValueError("Holdout horizon must be >= 1 and leave at least 5 training days.")
    t = np.arange(n, dtype=float)
    tail = slice(train, n)

    sir = fit_sir(I_obs[:train], R_obs[:train], N)
    _, I_s, R_s = simulate_sir(sir["beta"], sir["gamma"], sir["N"], sir["S0"],
                               sir["I0"], sir["R_init"], t)
    seir = fit_seir(E_obs[:train], I_obs[:train], R_obs[:train], N)
    _, _, I_e, R_e = simulate_seir(seir["beta"], seir["sigma"], seir["gamma"], seir["N"],
                                   seir["S0"], seir["E0"], seir["I0"], seir["R_init"], t)
    persist_I = np.full(n - train, I_obs[train - 1])
    persist_R = np.full(n - train, R_obs[train - 1])
    predictions = {
        "SIR (out-of-sample)": (I_s[tail], R_s[tail]),
        "SEIR (out-of-sample)": (I_e[tail], R_e[tail]),
        "Persistence baseline": (persist_I, persist_R),
    }
    truth = (I_obs[tail], R_obs[tail])
    return predictions, truth


# ------------------------------------------------------------ consistency
def check_conservation(arrays, total, label, tolerance=1e-6):
    """Check that compartments sum to ``total`` and are finite and non-negative."""
    issues = []
    stacked = np.sum([np.asarray(a, dtype=float) for a in arrays.values()], axis=0)
    max_dev = float(np.max(np.abs(stacked - total)))
    if max_dev > tolerance * max(1.0, float(total)):
        issues.append(f"{label}: compartments do not sum to {total} (max deviation {max_dev:.6g}).")
    for name, arr in arrays.items():
        arr = np.asarray(arr, dtype=float)
        if not np.all(np.isfinite(arr)):
            issues.append(f"{label}: compartment {name} contains non-finite values.")
        elif arr.size and arr.min() < -1e-9 * max(1.0, float(total)):
            issues.append(f"{label}: compartment {name} has negative values (min {arr.min():.6g}).")
    return issues


def write_analysis_summary(path, sections):
    """Write the analysis report. ``sections`` is a list of (title, list_of_lines)."""
    lines = [
        "Analysis summary",
        "================",
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
    ]
    for title, body in sections:
        lines.append(title)
        lines.append("-" * len(title))
        lines.extend(body)
        lines.append("")
    return write_lines(path, lines)
