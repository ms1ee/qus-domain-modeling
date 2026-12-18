"""Prediction error, sensitivity analysis and latent-period comparison."""

import logging
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from utils import write_csv, write_text

LOGGER = logging.getLogger("epidemic")


def mse(obs, pred) -> float:
    """Mean squared error."""
    obs = np.asarray(obs, dtype=float)
    pred = np.asarray(pred, dtype=float)
    if obs.shape != pred.shape or obs.size == 0:
        raise ValueError("observed and predicted series must have the same non-zero length")
    return float(np.mean((obs - pred) ** 2))


def mae(obs, pred) -> float:
    """Mean absolute error."""
    obs = np.asarray(obs, dtype=float)
    pred = np.asarray(pred, dtype=float)
    if obs.shape != pred.shape or obs.size == 0:
        raise ValueError("observed and predicted series must have the same non-zero length")
    return float(np.mean(np.abs(obs - pred)))


def simulate_fitted_models(daily: pd.DataFrame, population: float,
                           estimates: Dict[str, Optional[dict]]) -> Dict[str, dict]:
    """Free-run simulations of the fitted models plus a one-day persistence baseline."""
    i_obs = daily["I"].to_numpy(dtype=float)
    r_obs = daily["R"].to_numpy(dtype=float)
    days = len(i_obs) - 1
    i0, r0 = float(i_obs[0]), float(r_obs[0])
    predictions: Dict[str, dict] = {}

    est = estimates.get("SI")
    if est is not None:
        beta = est["parameters"]["beta_eff"]
        res = SIModel({"N": population, "beta": beta, "r": 1.0, "S0": population - i0,
                       "I0": i0, "days": days, "dt": 1.0}).run_simulation()
        predictions["SI"] = {"I": res["I"], "R": None}

    est = estimates.get("SIR")
    if est is not None:
        p = est["parameters"]
        res = SIRModel({"N": population, "beta": p["beta"], "gamma": p["gamma"],
                        "S0": population - i0 - r0, "I0": i0, "R0": r0,
                        "days": days, "dt": 1.0}).run_simulation()
        predictions["SIR"] = {"I": res["I"], "R": res["R"]}

    est = estimates.get("SEIR")
    if est is not None:
        p = est["parameters"]
        e0 = float(daily["E"].iloc[0])
        res = SEIRModel({"N": population, "beta": p["beta_eff"], "sigma": p["sigma"],
                         "gamma": p["gamma"], "r": 1.0, "S0": population - e0 - i0 - r0,
                         "E0": e0, "I0": i0, "R0": r0, "days": days,
                         "dt": 1.0}).run_simulation()
        predictions["SEIR"] = {"I": res["I"], "R": res["R"]}

    predictions["Naive persistence"] = {
        "I": np.concatenate([[i_obs[0]], i_obs[:-1]]),
        "R": np.concatenate([[r_obs[0]], r_obs[:-1]]),
    }
    return predictions


def compare_models(daily: pd.DataFrame, predictions: Dict[str, dict], path) -> List[dict]:
    """Compute MSE and MAE for each model and write the comparison report."""
    i_obs = daily["I"].to_numpy(dtype=float)
    r_obs = daily["R"].to_numpy(dtype=float)
    rows = []
    for name, pred in predictions.items():
        row = {"model": name,
               "mse_I": mse(i_obs, pred["I"]), "mae_I": mae(i_obs, pred["I"]),
               "mse_R": None, "mae_R": None}
        if pred["R"] is not None:
            row["mse_R"] = mse(r_obs, pred["R"])
            row["mae_R"] = mae(r_obs, pred["R"])
        rows.append(row)

    def score(row):
        parts = [row["mae_I"]] + ([row["mae_R"]] if row["mae_R"] is not None else [])
        return float(np.mean(parts))

    ranked = sorted(rows, key=score)
    lines = ["Model comparison (free-run predictions vs. Hubei daily data)",
             "Score = mean of MAE over the available series (I, R); lower is better",
             "",
             f"{'model':<20}{'MSE_I':>16}{'MAE_I':>14}{'MSE_R':>16}{'MAE_R':>14}{'score':>14}"]
    for row in rows:
        mse_r = "n/a" if row["mse_R"] is None else f"{row['mse_R']:.4g}"
        mae_r = "n/a" if row["mae_R"] is None else f"{row['mae_R']:.4g}"
        lines.append(f"{row['model']:<20}{row['mse_I']:>16.4g}{row['mae_I']:>14.4g}"
                     f"{mse_r:>16}{mae_r:>14}{score(row):>14.4g}")
    lines.append("")
    lines.append(f"Best model by score: {ranked[0]['model']}")
    lines.append("Note: 'Naive persistence' predicts each day from the previous day and "
                 "is a reference baseline, not a dynamical model.")
    write_text(path, "\n".join(lines) + "\n")
    return rows


def _seir_metrics(config: dict) -> dict:
    """Run an SEIR configuration and summarise its epidemic curve."""
    result = SEIRModel(config).run_simulation()
    infected = result["I"]
    return {
        "R0": result["R0_basic"],
        "peak_infected": float(infected.max()),
        "peak_day": int(np.argmax(infected)),
        "final_recovered": float(result["R"][-1]),
    }


def _relative_change(base: float, plus: float, minus: float, delta: float) -> float:
    """Normalised local sensitivity (elasticity) from a +/- delta perturbation."""
    if abs(base) < 1e-12 or delta == 0:
        return float("nan")
    return float(((plus - minus) / base) / (2.0 * delta))


def run_sensitivity(base_config: dict, factors, parameters, delta: float,
                    csv_path, summary_path) -> dict:
    """Vary each parameter by the given factors and write sensitivity results.

    Writes a CSV table (one row per parameter and factor) and a summary with
    the elasticities of the peak infected count and final recovered count.
    """
    base = _seir_metrics(base_config)
    rows = []
    for param in parameters:
        base_value = float(base_config[param])
        for factor in factors:
            cfg = dict(base_config)
            cfg[param] = base_value * factor
            metrics = _seir_metrics(cfg)
            rows.append([param, factor, cfg[param], metrics["R0"],
                         metrics["peak_infected"], metrics["peak_day"],
                         metrics["final_recovered"]])
    write_csv(csv_path, ["parameter", "factor", "value", "R0_basic", "peak_infected",
                         "peak_day", "final_recovered"], rows)

    elasticities = {}
    for param in parameters:
        base_value = float(base_config[param])
        plus = _seir_metrics({**base_config, param: base_value * (1 + delta)})
        minus = _seir_metrics({**base_config, param: base_value * (1 - delta)})
        elasticities[param] = {
            "R0_basic": _relative_change(base["R0"], plus["R0"], minus["R0"], delta),
            "peak_infected": _relative_change(base["peak_infected"], plus["peak_infected"],
                                              minus["peak_infected"], delta),
            "final_recovered": _relative_change(base["final_recovered"],
                                                plus["final_recovered"],
                                                minus["final_recovered"], delta),
        }

    lines = ["Sensitivity analysis summary (SEIR model)",
             f"Base: R0={base['R0']:.4f}, peak infected={base['peak_infected']:.2f} "
             f"on day {base['peak_day']}, final recovered={base['final_recovered']:.2f}",
             f"Perturbation: +/-{delta * 100:.0f}% around the base value",
             "Elasticity = (relative change of output) / (relative change of parameter)",
             ""]
    for param, values in elasticities.items():
        lines.append(f"{param}: R0 {values['R0_basic']:+.3f}, "
                     f"peak infected {values['peak_infected']:+.3f}, "
                     f"final recovered {values['final_recovered']:+.3f}")
    most = max(elasticities, key=lambda p: abs(elasticities[p]["peak_infected"])
               if np.isfinite(elasticities[p]["peak_infected"]) else -1)
    lines.append("")
    lines.append(f"Most influential parameter on peak infected count: {most}")
    write_text(summary_path, "\n".join(lines) + "\n")
    return {"base": base, "elasticities": elasticities, "rows": rows}


def latent_period_comparison(base_config: dict, epsilon: float, path) -> dict:
    """Compare SEIR without (epsilon=0) and with infectious incubation (epsilon>0)."""
    without = _seir_metrics({**base_config, "epsilon": 0.0})
    with_latent = _seir_metrics({**base_config, "epsilon": float(epsilon)})
    lines = ["Latent-period infectiousness comparison (SEIR)",
             f"Relative infectiousness of exposed individuals: epsilon = {epsilon}",
             "",
             f"{'scenario':<34}{'R0':>10}{'peak I':>14}{'peak day':>10}{'final R':>14}",
             f"{'exposed not infectious':<34}{without['R0']:>10.4f}"
             f"{without['peak_infected']:>14.2f}{without['peak_day']:>10d}"
             f"{without['final_recovered']:>14.2f}",
             f"{'exposed infectious (epsilon)':<34}{with_latent['R0']:>10.4f}"
             f"{with_latent['peak_infected']:>14.2f}{with_latent['peak_day']:>10d}"
             f"{with_latent['final_recovered']:>14.2f}",
             "",
             f"Change in R0: {with_latent['R0'] - without['R0']:+.4f}",
             f"Change in peak infected: {with_latent['peak_infected'] - without['peak_infected']:+.2f}",
             f"Change in final recovered: {with_latent['final_recovered'] - without['final_recovered']:+.2f}"]
    write_text(path, "\n".join(lines) + "\n")
    return {"without_latent_infectiousness": without, "with_latent_infectiousness": with_latent}
