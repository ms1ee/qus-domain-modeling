"""Model evaluation: sensitivity analysis, prediction error, latent-period
comparison and isolation-strategy inhibition analysis."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd

from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.seir_model import SEIRModel
from models.spatial_brownian_model import DEFAULT_CONFIG as SPATIAL_DEFAULTS
from models.spatial_brownian_model import SpatialBrownianModel
from settings import RESULTS_DIR, get_logger, write_text_file

logger = get_logger("model_evaluation")

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")
SENSITIVITY_VARIATIONS = (-0.2, -0.1, 0.1, 0.2)

ISOLATION_STRATEGIES = {
    "no_isolation": {"isolation_enabled": False},
    "exposed_only": {"isolation_enabled": True, "v2": 0.0},
    "infectious_only": {"isolation_enabled": True, "v1": 0.0},
    "default_v1_v2": {"isolation_enabled": True},
    "strong_isolation": {"isolation_enabled": True, "v1": 0.5, "v2": 0.5},
}


def peak_info(series) -> tuple:
    """Return (peak value, index of the peak) of a series."""
    arr = np.asarray(series, dtype=float)
    idx = int(np.argmax(arr))
    return float(arr[idx]), idx


def mse(pred, obs) -> float:
    """Mean squared error."""
    return float(np.mean((np.asarray(pred) - np.asarray(obs)) ** 2))


def mae(pred, obs) -> float:
    """Mean absolute error."""
    return float(np.mean(np.abs(np.asarray(pred) - np.asarray(obs))))


def _run_seir(config: dict) -> tuple:
    """Run SEIR and return (model, result)."""
    model = SEIRModel(config)
    return model, model.run_simulation()


# ------------------------------------------------------------- sensitivity
def run_sensitivity_analysis(base_config=None,
                             parameters=SENSITIVITY_PARAMETERS,
                             variations=SENSITIVITY_VARIATIONS) -> pd.DataFrame:
    """One-at-a-time sensitivity of SEIR outputs to relative parameter changes.

    Outputs: peak infected count, day of peak, final epidemic size and R0.
    Elasticity = (relative change of output) / (relative change of input).
    """
    base = {**SEIR_DEFAULTS, **(base_config or {})}
    base_model, base_res = _run_seir(base)
    base_peak, base_peak_day = peak_info(base_res["I"])
    base_final = base_model.N - base_res["S"][-1]

    rows = [{
        "parameter": "baseline", "relative_change": 0.0, "value": float("nan"),
        "peak_infected": base_peak, "peak_day": base_peak_day,
        "final_size": base_final, "R0_basic": base_res["R0_basic"],
        "rel_change_peak": 0.0, "rel_change_final": 0.0,
        "elasticity_peak": float("nan"), "elasticity_final": float("nan"),
    }]
    for name in parameters:
        for var in variations:
            cfg = dict(base)
            cfg[name] = base[name] * (1.0 + var)
            model, res = _run_seir(cfg)
            peak, peak_day = peak_info(res["I"])
            final = model.N - res["S"][-1]
            rel_peak = (peak - base_peak) / base_peak if base_peak > 0 else 0.0
            rel_final = (final - base_final) / base_final if base_final > 0 else 0.0
            rows.append({
                "parameter": name, "relative_change": var, "value": cfg[name],
                "peak_infected": peak, "peak_day": peak_day,
                "final_size": final, "R0_basic": res["R0_basic"],
                "rel_change_peak": rel_peak, "rel_change_final": rel_final,
                "elasticity_peak": rel_peak / var,
                "elasticity_final": rel_final / var,
            })
    return pd.DataFrame(rows)


def write_sensitivity_outputs(df: pd.DataFrame, csv_path: Path, summary_path: Path) -> None:
    """Save the sensitivity table (CSV) and a short ranking summary (text)."""
    Path(csv_path).parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(csv_path, index=False)
    varied = df[df["parameter"] != "baseline"]
    lines = ["Sensitivity analysis summary (SEIR model)",
             "Elasticity = relative change of output / relative change of parameter.",
             ""]
    ranking = []
    for name, group in varied.groupby("parameter", sort=False):
        ranking.append((name,
                        float(group["elasticity_peak"].abs().mean()),
                        float(group["elasticity_final"].abs().mean())))
    ranking.sort(key=lambda row: row[1], reverse=True)
    lines.append("parameter | mean |elasticity| peak infected | mean |elasticity| final size")
    for name, ep, ef in ranking:
        lines.append(f"{name} | {ep:.4f} | {ef:.4f}")
    if ranking:
        lines.append("")
        lines.append(f"Most influential parameter on peak infections: {ranking[0][0]}")
    write_text_file(summary_path, lines)


# ----------------------------------------------------- prediction accuracy
def compare_models(fits: dict, path: Path = RESULTS_DIR / "model_comparison.txt") -> list:
    """Compare held-out prediction accuracy (MSE, MAE) of fitted models.

    Models predict days after the training window; errors are reported for
    every observed variable.  Returns the list of result rows.
    """
    lines = ["Model prediction accuracy (held-out days after the training window)", ""]
    rows = []
    for kind, fit in fits.items():
        n_train = fit["n_train"]
        obs = fit["observed"]
        pred = fit["predicted"]
        for j, name in enumerate(fit["observed_names"]):
            test_obs = obs[n_train:, j]
            test_pred = pred[n_train:, j]
            rows.append({
                "model": kind,
                "variable": name,
                "n_test": int(test_obs.size),
                "MSE": mse(test_pred, test_obs),
                "MAE": mae(test_pred, test_obs),
            })
    lines.append(f"{'model':<8}{'variable':<10}{'n_test':>8}{'MSE':>22}{'MAE':>18}")
    for row in rows:
        lines.append(f"{row['model']:<8}{row['variable']:<10}{row['n_test']:>8}"
                     f"{row['MSE']:>22.6g}{row['MAE']:>18.6g}")
    common = [r for r in rows if r["variable"] == "I"]
    if common:
        best = min(common, key=lambda r: (np.nan_to_num(r["MSE"], nan=np.inf)))
        lines.append("")
        lines.append(f"Best model on active infected cases (lowest MSE): {best['model']}")
    write_text_file(path, lines)
    return rows


# ------------------------------------------------------- latent period
def run_latent_period_comparison(base_config=None,
                                 epsilons=(0.0, 0.5, 1.0),
                                 path: Path = RESULTS_DIR / "latent_period_comparison.txt") -> list:
    """Compare SEIR models with and without infectiousness during incubation.

    epsilon = 0 means exposed individuals are not infectious; epsilon > 0 is
    their relative infectiousness.  R0 with latent-period infectiousness is
    beta * r * (epsilon / sigma + 1 / gamma).
    """
    base = {**SEIR_DEFAULTS, **(base_config or {})}
    rows = []
    for eps in epsilons:
        model, res = _run_seir({**base, "epsilon": eps})
        peak, peak_day = peak_info(res["I"])
        final = model.N - res["S"][-1]
        if model.sigma > 0 and model.gamma > 0:
            r0_eff = model.beta * model.r * (eps / model.sigma + 1.0 / model.gamma)
        else:
            r0_eff = float("inf")
        rows.append({"epsilon": eps, "R0_effective": r0_eff, "peak_infected": peak,
                     "peak_day": peak_day, "final_size": final})
    baseline = rows[0]
    lines = ["Latent-period infectiousness comparison (SEIR)",
             "epsilon = relative infectiousness of exposed individuals (0 = not infectious)",
             ""]
    lines.append(f"{'epsilon':>8}{'R0_eff':>10}{'peak_I':>14}{'peak_day':>10}"
                 f"{'final_size':>14}{'d_peak':>14}{'d_final':>14}")
    for row in rows:
        lines.append(
            f"{row['epsilon']:>8.2f}{row['R0_effective']:>10.4f}{row['peak_infected']:>14.2f}"
            f"{row['peak_day']:>10d}{row['final_size']:>14.2f}"
            f"{row['peak_infected'] - baseline['peak_infected']:>14.2f}"
            f"{row['final_size'] - baseline['final_size']:>14.2f}")
    lines.append("")
    lines.append("d_peak and d_final are differences with respect to epsilon = 0.")
    write_text_file(path, lines)
    return rows


# ---------------------------------------------------- isolation strategies
def run_isolation_strategies(base_config=None, strategies=ISOLATION_STRATEGIES) -> dict:
    """Run the spatial model under several isolation strategies with the same seed.

    Returns a dict keyed by strategy name with peak infected, peak day, total
    infected (ever exposed or infected) and final recovered counts.
    """
    base = {**SPATIAL_DEFAULTS, **(base_config or {})}
    results = {}
    for name, overrides in strategies.items():
        model = SpatialBrownianModel({**base, **overrides})
        hist = model.run_simulation()
        peak, peak_day = peak_info(hist["I"])
        results[name] = {
            "peak_infected": peak,
            "peak_day": peak_day,
            "total_infected": float(model.num_individuals - hist["S"][-1]),
            "final_recovered": float(hist["R"][-1]),
        }
        logger.info("strategy %s: peak=%d total=%d", name, peak, results[name]["total_infected"])
    return results


def write_isolation_strategies(results: dict, path: Path) -> list:
    """Write the isolation inhibition analysis; returns summary lines."""
    base = results.get("no_isolation")
    lines = ["Spatial isolation strategy comparison (Brownian motion model)",
             "Reductions are relative to the no-isolation run with the same seed.", ""]
    lines.append(f"{'strategy':<18}{'peak_I':>10}{'peak_day':>10}{'total_inf':>12}"
                 f"{'peak_red_%':>12}{'total_red_%':>13}")
    for name, res in results.items():
        if base and base["peak_infected"] > 0:
            peak_red = 100.0 * (base["peak_infected"] - res["peak_infected"]) / base["peak_infected"]
        else:
            peak_red = 0.0
        if base and base["total_infected"] > 0:
            total_red = 100.0 * (base["total_infected"] - res["total_infected"]) / base["total_infected"]
        else:
            total_red = 0.0
        lines.append(f"{name:<18}{res['peak_infected']:>10.0f}{res['peak_day']:>10d}"
                     f"{res['total_infected']:>12.0f}{peak_red:>12.2f}{total_red:>13.2f}")
    write_text_file(path, lines)
    return lines
