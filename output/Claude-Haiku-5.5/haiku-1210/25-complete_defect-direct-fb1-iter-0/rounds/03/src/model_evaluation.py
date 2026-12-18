"""Prediction error metrics, model comparison and latent-period infectiousness study."""

import math
from pathlib import Path

import numpy as np

from models.integrator import rk4_integrate
from validation import require_positive


def _pair(observed, predicted):
    """Convert two sequences to float arrays and check they are comparable."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError(f"shape mismatch: observed {obs.shape} vs predicted {pred.shape}")
    if obs.size == 0:
        raise ValueError("cannot compute error metrics on empty arrays")
    if not (np.all(np.isfinite(obs)) and np.all(np.isfinite(pred))):
        raise ValueError("error metrics require finite values")
    return obs, pred


def compute_mse(observed, predicted):
    """Mean squared error."""
    obs, pred = _pair(observed, predicted)
    return float(np.mean((obs - pred) ** 2))


def compute_mae(observed, predicted):
    """Mean absolute error."""
    obs, pred = _pair(observed, predicted)
    return float(np.mean(np.abs(obs - pred)))


def compare_predictions(observed, predictions):
    """Compute MSE, MAE and RMSE per model; rows are sorted by MSE (best first)."""
    rows = []
    for name, pred in predictions.items():
        if pred is None:
            continue
        mse = compute_mse(observed, pred)
        rows.append({
            "model": name,
            "MSE": mse,
            "MAE": compute_mae(observed, pred),
            "RMSE": math.sqrt(mse),
        })
    rows.sort(key=lambda row: row["MSE"])
    return rows


def write_model_comparison(rows, path, target_name="I"):
    """Write the model comparison table and a short conclusion to a text file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"Model prediction accuracy for target series '{target_name}'",
             "=" * 60,
             f"{'model':<10s}{'MSE':>18s}{'MAE':>18s}{'RMSE':>18s}"]
    for row in rows:
        lines.append(
            f"{row['model']:<10s}{row['MSE']:>18.4f}{row['MAE']:>18.4f}{row['RMSE']:>18.4f}"
        )
    if rows:
        lines.append("")
        lines.append(f"Conclusion: {rows[0]['model']} gives the most accurate fit "
                     f"(lowest MSE = {rows[0]['MSE']:.4f}).")
    text = "\n".join(lines) + "\n"
    path.write_text(text, encoding="utf-8")
    return text


def simulate_latent_variant(params, N, E0, I0, days, latent_factor):
    """SEIR run where exposed individuals transmit with weight latent_factor.

    latent_factor = 0 gives the standard model; 1 treats exposed individuals as
    fully infectious during the incubation period.
    """
    beta = float(params["beta"])
    sigma = float(params["sigma"])
    gamma = float(params["gamma"])
    require_positive("N", N)
    S0 = N - E0 - I0
    if S0 < 0:
        raise ValueError("E0 + I0 exceeds the population")

    def rhs(y):
        S, E, I, _R = y
        infection = beta * S * (I + latent_factor * E) / N
        return np.array([
            -infection,
            infection - sigma * E,
            sigma * E - gamma * I,
            gamma * I,
        ])

    traj = rk4_integrate(rhs, [S0, E0, I0, 0.0], days, 1.0)
    return {"S": traj[:, 0], "E": traj[:, 1], "I": traj[:, 2], "R": traj[:, 3]}


def _summarise_variant(traj, N):
    """Peak and final-size statistics for a simulated variant."""
    I = traj["I"]
    peak = int(np.argmax(I))
    return {
        "peak_I": float(I[peak]),
        "peak_day": float(peak),
        "peak_E": float(np.max(traj["E"])),
        "final_attack_rate": float((N - traj["S"][-1]) / N),
        "final_R": float(traj["R"][-1]),
    }


def compare_latent_infectiousness(params, N, E0, I0, days):
    """Compare the SEIR model with and without infectiousness during incubation."""
    without = simulate_latent_variant(params, N, E0, I0, days, 0.0)
    with_latent = simulate_latent_variant(params, N, E0, I0, days, 1.0)
    return {
        "parameters": {k: float(params[k]) for k in ("beta", "sigma", "gamma")},
        "N": float(N),
        "without_latent_infectiousness": _summarise_variant(without, N),
        "with_latent_infectiousness": _summarise_variant(with_latent, N),
    }


def write_latent_period_comparison(comparison, path):
    """Write the latent-period infectiousness comparison to a text file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    p = comparison["parameters"]
    lines = [
        "Infectiousness during the incubation (latent) period",
        "=" * 60,
        f"beta={p['beta']:.6g}, sigma={p['sigma']:.6g}, gamma={p['gamma']:.6g}, "
        f"N={comparison['N']:.0f}",
        "",
    ]
    for key, title in (("without_latent_infectiousness", "Without latent infectiousness"),
                       ("with_latent_infectiousness", "With latent infectiousness")):
        stats = comparison[key]
        lines.append(title)
        lines.append(f"  peak infectious count : {stats['peak_I']:.4f}")
        lines.append(f"  peak day              : {stats['peak_day']:.0f}")
        lines.append(f"  peak exposed count    : {stats['peak_E']:.4f}")
        lines.append(f"  final attack rate     : {stats['final_attack_rate']:.6f}")
        lines.append("")
    diff = (comparison["with_latent_infectiousness"]["final_attack_rate"]
            - comparison["without_latent_infectiousness"]["final_attack_rate"])
    lines.append(f"Change in final attack rate due to latent infectiousness: {diff:+.6f}")
    text = "\n".join(lines) + "\n"
    path.write_text(text, encoding="utf-8")
    return text
