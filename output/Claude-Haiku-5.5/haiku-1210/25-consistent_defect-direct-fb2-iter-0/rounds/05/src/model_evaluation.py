"""Model evaluation: sensitivity analysis, prediction errors and latent-period study."""

import logging

import numpy as np
import pandas as pd

from models.integrator import rk4_integrate
from models.seir_model import SEIRModel, basic_reproduction
from utils import ensure_dir, write_text

logger = logging.getLogger(__name__)


# --------------------------------------------------------------- error metrics
def mse_mae(observed, predicted):
    """Mean squared error and mean absolute error ignoring non-finite pairs."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    n = min(len(obs), len(pred))
    obs, pred = obs[:n], pred[:n]
    mask = np.isfinite(obs) & np.isfinite(pred)
    if not mask.any():
        return float("nan"), float("nan")
    diff = obs[mask] - pred[mask]
    return float(np.mean(diff ** 2)), float(np.mean(np.abs(diff)))


def compare_predictions(observed_I, predictions, path):
    """Compare model predictions of I(t) with observations (MSE and MAE).

    ``predictions`` maps a model name to its predicted I array. Writes a text
    report and returns the list of rows sorted by MSE.
    """
    rows = []
    for name, pred in predictions.items():
        if pred is None:
            continue
        mse, mae = mse_mae(observed_I, pred)
        rows.append({"model": name, "MSE": mse, "MAE": mae,
                     "RMSE": float(np.sqrt(mse)) if np.isfinite(mse) else float("nan")})
    rows.sort(key=lambda r: (np.inf if not np.isfinite(r["MSE"]) else r["MSE"]))
    lines = ["Model prediction error comparison (active infections I(t))", "=" * 60,
             f"{'model':<10}{'MSE':>18}{'MAE':>16}{'RMSE':>16}"]
    for r in rows:
        lines.append(f"{r['model']:<10}{r['MSE']:>18.4f}{r['MAE']:>16.4f}{r['RMSE']:>16.4f}")
    if rows and np.isfinite(rows[0]["MSE"]):
        lines.append("")
        lines.append(f"Best prediction accuracy (lowest MSE): {rows[0]['model']}")
    write_text(path, "\n".join(lines) + "\n")
    return rows


# ------------------------------------------------------------- sensitivity
def _seir_metrics(res):
    """Peak infections, peak day, final size and basic R0 of an SEIR run."""
    i_curve = res["I"]
    peak = int(np.argmax(i_curve))
    return {
        "peak_I": float(i_curve[peak]),
        "peak_day": float(res["time"][peak]),
        "final_size": float(res["R"][-1]),
        "R0_basic": float(res["R0_basic"]),
    }


def run_sensitivity_analysis(base_config, csv_path, summary_path,
                             params=("beta", "sigma", "gamma", "r"),
                             factors=(0.8, 0.9, 1.1, 1.2)):
    """Vary each parameter by the given factors and record outcome changes.

    Writes a CSV with one row per (parameter, factor) and a summary with the
    elasticity of the final epidemic size with respect to each parameter.
    """
    base = _seir_metrics(SEIRModel(base_config).run_simulation())
    rows = []
    for p in params:
        for f in factors:
            cfg = dict(base_config)
            cfg[p] = base_config[p] * f
            try:
                metrics = _seir_metrics(SEIRModel(cfg).run_simulation())
            except ValueError as exc:
                logger.warning("sensitivity case %s x%.2f skipped: %s", p, f, exc)
                continue
            rows.append({
                "parameter": p,
                "factor": f,
                "value": cfg[p],
                **metrics,
                "peak_change_pct": 100.0 * (metrics["peak_I"] - base["peak_I"]) / base["peak_I"]
                if base["peak_I"] > 0 else float("nan"),
                "final_change_pct": 100.0 * (metrics["final_size"] - base["final_size"]) / base["final_size"]
                if base["final_size"] > 0 else float("nan"),
            })
    df = pd.DataFrame(rows)
    ensure_dir(csv_path.parent if hasattr(csv_path, "parent") else ".")
    df.to_csv(csv_path, index=False)

    lines = ["Sensitivity analysis of SEIR outcomes", "=" * 40,
             f"Baseline: peak I={base['peak_I']:.2f} at day {base['peak_day']:.0f}, "
             f"final size={base['final_size']:.2f}, R0={base['R0_basic']:.3f}",
             "Elasticity = relative change of final size / relative change of parameter",
             ""]
    most_sensitive, best = None, -1.0
    for p in params:
        sub = df[df["parameter"] == p].sort_values("factor")
        if len(sub) < 2 or base["final_size"] <= 0:
            lines.append(f"{p}: insufficient data")
            continue
        lo, hi = sub.iloc[0], sub.iloc[-1]
        d_param = (hi["factor"] - lo["factor"])
        rel_final = (hi["final_size"] - lo["final_size"]) / base["final_size"]
        elasticity = rel_final / d_param
        lines.append(f"{p}: elasticity of final size = {elasticity:+.3f}; "
                     f"peak I range [{sub['peak_I'].min():.1f}, {sub['peak_I'].max():.1f}]")
        if abs(elasticity) > best:
            best, most_sensitive = abs(elasticity), p
    if most_sensitive is not None:
        lines.append("")
        lines.append(f"Most sensitive parameter (final size): {most_sensitive}")
    write_text(summary_path, "\n".join(lines) + "\n")
    return df


# ------------------------------------------------------------- latent period
def simulate_latent_infectiousness(config, eps):
    """SEIR where exposed individuals transmit with relative weight eps.

    Force of infection = beta * r * S * (I + eps * E) / N.
    eps = 0 is the classic model without infectiousness in the latent period.
    """
    N = float(config["N"])
    contact = float(config["beta"]) * float(config["r"])
    sigma = float(config["sigma"])
    gamma = float(config["gamma"])

    def rhs(y):
        s, e, i, _ = y
        force = contact * s * (i + eps * e) / N
        return np.array([-force, force - sigma * e, sigma * e - gamma * i, gamma * i])

    y0 = [float(config["S0"]), float(config["E0"]), float(config["I0"]), float(config["R0"])]
    traj = rk4_integrate(rhs, y0, int(config["days"]), float(config["dt"]))
    return {"time": np.arange(int(config["days"]) + 1, dtype=float),
            "S": traj[:, 0], "E": traj[:, 1], "I": traj[:, 2], "R": traj[:, 3]}


def compare_latent_infectiousness(base_config, eps_with, path):
    """Compare SEIR without (eps=0) and with (eps=eps_with) latent infectiousness."""
    scenarios = {"without_latent_infectiousness": 0.0,
                 "with_latent_infectiousness": float(eps_with)}
    results = {}
    lines = ["Latent (incubation) period infectiousness comparison", "=" * 60]
    for name, eps in scenarios.items():
        res = simulate_latent_infectiousness(base_config, eps)
        peak = int(np.argmax(res["I"]))
        contact = float(base_config["beta"]) * float(base_config["r"])
        gamma = float(base_config["gamma"])
        sigma = float(base_config["sigma"])
        r0_eff = contact * (float(base_config["S0"]) / float(base_config["N"])) * (
            1.0 / gamma + eps / sigma) if gamma > 0 and sigma > 0 else float("inf")
        results[name] = {
            "eps": eps,
            "peak_I": float(res["I"][peak]),
            "peak_day": float(res["time"][peak]),
            "final_size": float(res["R"][-1]),
            "R0_effective": r0_eff,
        }
        lines.append(f"{name} (eps={eps}):")
        lines.append(f"  peak I = {results[name]['peak_I']:.2f} at day {results[name]['peak_day']:.0f}")
        lines.append(f"  final size = {results[name]['final_size']:.2f}")
        lines.append(f"  effective R0 = {r0_eff:.4f}")
    a, b = results["without_latent_infectiousness"], results["with_latent_infectiousness"]
    lines.append("")
    lines.append(f"Peak I increase due to latent infectiousness: {b['peak_I'] - a['peak_I']:+.2f}")
    lines.append(f"Final size increase: {b['final_size'] - a['final_size']:+.2f}")
    write_text(path, "\n".join(lines) + "\n")
    return results


def basic_r0_from_config(config):
    """Convenience wrapper returning the basic reproduction number of a config."""
    return basic_reproduction(float(config["beta"]), float(config["r"]), float(config["gamma"]))
