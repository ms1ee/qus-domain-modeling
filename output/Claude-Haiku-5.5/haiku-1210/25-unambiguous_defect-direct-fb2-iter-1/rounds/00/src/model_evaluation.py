"""Model evaluation: prediction errors, sensitivity, latent-period and isolation studies."""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from config import write_text_file
from models.seir_model import SEIRModel
from models.spatial_brownian_model import SpatialBrownianModel, set_random_seed

logger = logging.getLogger(__name__)

SENSITIVITY_PARAMETERS = ("beta", "sigma", "gamma", "r")


def prediction_errors(observed, predicted) -> dict:
    """MSE, MAE and RMSE between two equal-length series (NaN pairs ignored)."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted must have the same shape")
    mask = np.isfinite(obs) & np.isfinite(pred)
    if not np.any(mask):
        return {"mse": float("nan"), "mae": float("nan"), "rmse": float("nan")}
    err = pred[mask] - obs[mask]
    mse = float(np.mean(err ** 2))
    return {"mse": mse, "mae": float(np.mean(np.abs(err))), "rmse": float(np.sqrt(mse))}


def compare_models(estimates: dict, path: Path | str) -> dict:
    """Compare fitted models by prediction error and write results/model_comparison.txt."""
    results: dict = {}
    for name in ("si", "sir", "seir"):
        est = estimates.get(name)
        if not est:
            continue
        metrics = {}
        for var in ("I", "R"):
            if var in est["predicted"]:
                metrics[var] = prediction_errors(est["observed"][var], est["predicted"][var])
        results[est["model"]] = metrics

    lines = ["Model prediction accuracy comparison",
             "Metrics computed against observed active cases (I) and removed (R).",
             ""]
    for model, metrics in results.items():
        lines.append(f"[{model}]")
        for var, vals in metrics.items():
            lines.append(f"  {var}: MSE={vals['mse']:.4f}  MAE={vals['mae']:.4f}  "
                         f"RMSE={vals['rmse']:.4f}")
        lines.append("")
    if results:
        ranked = sorted(results.items(), key=lambda kv: kv[1].get("I", {}).get("mse", np.inf))
        best = ranked[0][0]
        lines.append(f"Conclusion: lowest MSE on active cases I is {best}.")
    else:
        lines.append("Conclusion: no model estimates available.")
    write_text_file(path, "\n".join(lines) + "\n")
    return results


def seir_metrics(sim: dict, population: float) -> dict:
    """Peak infection, peak day, final size and total infections of an SEIR run."""
    infected = sim["I"]
    peak_idx = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[peak_idx]),
        "peak_day": float(sim["time"][peak_idx]),
        "final_size": float(sim["R"][-1] / population),
        "total_infected": float(population - sim["S"][-1]),
    }


def _elasticity(sub: pd.DataFrame, column: str, variation: float) -> float:
    """Central-difference elasticity of ``column`` with respect to a parameter."""
    try:
        high = sub.loc["high", column]
        low = sub.loc["low", column]
        base = sub.loc["base", column]
    except KeyError:
        return float("nan")
    if base == 0:
        return float("nan")
    return float(((high - low) / base) / (2.0 * variation))


def run_sensitivity(base_config: dict, variation: float = 0.2,
                    csv_path: Path | str | None = None,
                    summary_path: Path | str | None = None) -> dict:
    """One-at-a-time sensitivity analysis of the SEIR model.

    Each parameter in SENSITIVITY_PARAMETERS is varied by -variation and
    +variation; peak infection, final size and elasticities are recorded.
    """
    if not 0.0 < variation < 1.0:
        raise ValueError("variation must lie in (0, 1)")
    base = dict(base_config)
    population = float(base.get("N", 10000))
    rows = []
    for name in SENSITIVITY_PARAMETERS:
        base_value = float(base[name])
        for label, mult in (("low", 1.0 - variation), ("base", 1.0),
                            ("high", 1.0 + variation)):
            cfg = dict(base)
            cfg[name] = base_value * mult
            try:
                sim = SEIRModel(cfg).run_simulation()
            except ValueError as exc:
                logger.warning("Sensitivity case %s/%s skipped: %s", name, label, exc)
                continue
            row = {"parameter": name, "case": label, "factor": mult,
                   "value": cfg[name], "R0_basic": sim["R0_basic"]}
            row.update(seir_metrics(sim, population))
            rows.append(row)

    table = pd.DataFrame(rows)
    elasticity: dict = {}
    for name in SENSITIVITY_PARAMETERS:
        sub = table[table["parameter"] == name].set_index("case")
        elasticity[name] = {
            "peak_infected": _elasticity(sub, "peak_infected", variation),
            "final_size": _elasticity(sub, "final_size", variation),
        }

    if csv_path is not None:
        Path(csv_path).parent.mkdir(parents=True, exist_ok=True)
        table.to_csv(csv_path, index=False, float_format="%.6g")

    if summary_path is not None:
        ranking = sorted(SENSITIVITY_PARAMETERS,
                         key=lambda p: -abs(np.nan_to_num(elasticity[p]["final_size"])))
        lines = ["SEIR sensitivity analysis summary",
                 f"Variation applied: +/-{variation * 100:.0f}% (one at a time)",
                 "Elasticity = (relative change of output) / (relative change of parameter)",
                 ""]
        for name in ranking:
            e = elasticity[name]
            lines.append(f"  {name}: elasticity(final size)={e['final_size']:.4f}, "
                         f"elasticity(peak infected)={e['peak_infected']:.4f}")
        lines.append("")
        lines.append(f"Most influential parameter on final size: {ranking[0]}")
        write_text_file(summary_path, "\n".join(lines) + "\n")
    return {"table": table, "elasticity": elasticity}


def compare_latent_infectiousness(base_config: dict, epsilon: float = 0.5,
                                  path: Path | str | None = None) -> dict:
    """Compare SEIR runs without and with infectiousness during the latent period."""
    population = float(base_config.get("N", 10000))
    cases = {"without_latent_infectiousness": 0.0,
             "with_latent_infectiousness": float(epsilon)}
    results = {}
    for name, eps in cases.items():
        cfg = dict(base_config)
        cfg["latent_infectivity"] = eps
        sim = SEIRModel(cfg).run_simulation()
        metrics = seir_metrics(sim, population)
        metrics["latent_infectivity"] = eps
        metrics["R0_basic"] = sim["R0_basic"]
        results[name] = metrics

    lines = ["Latent-period infectiousness comparison (SEIR model)",
             f"Relative infectiousness of exposed individuals in the second case: {epsilon}",
             ""]
    for name, m in results.items():
        lines.append(f"[{name}]")
        lines.append(f"  latent infectivity = {m['latent_infectivity']}")
        lines.append(f"  peak infected = {m['peak_infected']:.1f} at day {m['peak_day']:.0f}")
        lines.append(f"  final epidemic size = {m['final_size']:.4f}")
        lines.append(f"  total infected = {m['total_infected']:.1f}")
        lines.append("")
    a = results["without_latent_infectiousness"]
    b = results["with_latent_infectiousness"]
    lines.append(f"Change in peak infected when latent period is infectious: "
                 f"{b['peak_infected'] - a['peak_infected']:+.1f}")
    lines.append(f"Change in final size: {b['final_size'] - a['final_size']:+.4f}")
    if path is not None:
        write_text_file(path, "\n".join(lines) + "\n")
    return results


def compare_isolation_strategies(base_config: dict, strategies: dict, seed: int,
                                 path: Path | str | None = None) -> dict:
    """Run the spatial model under several isolation strategies (v1, v2 pairs)."""
    population = float(base_config.get("num_individuals", 2500))
    results = {}
    for name, (v1, v2) in strategies.items():
        set_random_seed(seed)
        cfg = dict(base_config)
        cfg["v1"] = float(v1)
        cfg["v2"] = float(v2)
        sim = SpatialBrownianModel(cfg).run_simulation()
        total = population - sim["S"][-1]
        results[name] = {
            "v1": float(v1),
            "v2": float(v2),
            "peak_infected": float(np.max(sim["I"])),
            "peak_day": float(sim["time"][int(np.argmax(sim["I"]))]),
            "total_infected": float(total),
            "peak_isolated": float(np.max(sim["isolated"])),
        }
    baseline = results.get("no_isolation", {}).get("total_infected")
    lines = ["Spatial Brownian model: isolation strategy comparison",
             f"Individuals: {int(population)}, seed: {seed}", ""]
    for name, m in results.items():
        inhibition = ""
        if baseline:
            inhibition = f", inhibition vs no isolation = {(baseline - m['total_infected']) / baseline:.2%}"
        lines.append(f"[{name}] v1={m['v1']:.4f} v2={m['v2']:.4f}")
        lines.append(f"  peak infected = {m['peak_infected']:.0f} at day {m['peak_day']:.0f}")
        lines.append(f"  total infected = {m['total_infected']:.0f}{inhibition}")
        lines.append(f"  peak isolated = {m['peak_isolated']:.0f}")
        lines.append("")
    if path is not None:
        write_text_file(path, "\n".join(lines) + "\n")
    return results
