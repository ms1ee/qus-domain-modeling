"""Sensitivity analysis, model comparison, latent-period study and spatial isolation strategies."""

import logging

import numpy as np
import pandas as pd

from config import save_csv, write_text_file
from models.numerics import integrate
from models.seir_model import SEIRModel
from models.spatial_brownian_model import SpatialBrownianModel

logger = logging.getLogger(__name__)


def epidemic_metrics(result, population):
    """Peak infected, peak day and final recovered count of a simulation result."""
    infected = np.asarray(result["I"], dtype=float)
    peak_index = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[peak_index]),
        "peak_day": float(result["time"][peak_index]),
        "final_size": float(result["R"][-1]),
        "total_infected": float(population - result["S"][-1]),
    }


def run_sensitivity_analysis(base_config, csv_path, summary_path,
                             factors=(0.5, 0.8, 1.0, 1.2, 1.5)):
    """Scale each SEIR rate by the given factors and record the effect on epidemic outcomes."""
    base_model = SEIRModel(base_config)
    population = base_model.N
    base_metrics = epidemic_metrics(base_model.run_simulation(), population)
    base_final = base_metrics["final_size"]
    rows = []
    for param in ("beta", "sigma", "gamma", "r"):
        for factor in factors:
            cfg = dict(base_config)
            cfg[param] = base_config[param] * factor
            result = SEIRModel(cfg).run_simulation()
            metrics = epidemic_metrics(result, population)
            rel_change = (100.0 * (metrics["final_size"] - base_final) / base_final
                          if base_final else float("nan"))
            rows.append({
                "parameter": param,
                "factor": factor,
                "value": cfg[param],
                "R0_basic": result["R0_basic"],
                "peak_infected": metrics["peak_infected"],
                "peak_day": metrics["peak_day"],
                "final_size": metrics["final_size"],
                "rel_change_final_size_pct": rel_change,
            })
    table = pd.DataFrame(rows)
    save_csv(table, csv_path)

    lines = ["Sensitivity analysis summary (SEIR model)",
             f"Baseline peak infected = {base_metrics['peak_infected']:.2f}, "
             f"baseline final size = {base_final:.2f}", ""]
    ranking = []
    for param in ("beta", "sigma", "gamma", "r"):
        subset = table[table["parameter"] == param]
        peak_range = subset["peak_infected"].max() - subset["peak_infected"].min()
        index = 100.0 * peak_range / base_metrics["peak_infected"] if base_metrics["peak_infected"] else 0.0
        ranking.append((index, param))
        lines.append(f"{param}: peak-infected variation range = {index:.2f}% of baseline "
                     f"over factors {list(factors)}")
    ranking.sort(reverse=True)
    lines.append("")
    lines.append("Ranking by influence on peak infected: " +
                 " > ".join(name for _, name in ranking))
    write_text_file("\n".join(lines), summary_path)
    return table


def compare_model_predictions(observed, results, path):
    """Compute MSE and MAE of each fitted model against observed daily series."""
    lines = ["Model prediction accuracy (fitted trajectories vs. observed data)", "",
             f"{'Model':<8}{'Variable':<10}{'MSE':>18}{'MAE':>16}"]
    scores = {}
    for res in results:
        for key, fitted in res["fitted"].items():
            obs = np.asarray(observed[key], dtype=float)[:len(fitted)]
            err = np.asarray(fitted, dtype=float) - obs
            mse = float(np.mean(err ** 2))
            mae = float(np.mean(np.abs(err)))
            scores[(res["model"], key)] = (mse, mae)
            lines.append(f"{res['model']:<8}{key:<10}{mse:>18.4f}{mae:>16.4f}")
    i_scores = {model: vals[0] for (model, key), vals in scores.items() if key == "I"}
    if i_scores:
        best = min(i_scores, key=i_scores.get)
        lines.append("")
        lines.append(f"Best model by MSE on infectious counts: {best}")
    write_text_file("\n".join(lines), path)
    return scores


def simulate_latent_infectiousness(config, latent_factor):
    """SEIR where exposed individuals transmit with weight latent_factor (0 = not infectious)."""
    N = float(config["N"])
    beta, sigma, gamma, r = (float(config[k]) for k in ("beta", "sigma", "gamma", "r"))
    coeff = beta * r

    def rhs(y):
        s, e, i, _ = y
        new = coeff * s * (i + latent_factor * e) / N
        return np.array([-new, new - sigma * e, sigma * e - gamma * i, gamma * i])

    y0 = [float(config["S0"]), float(config["E0"]), float(config["I0"]), float(config["R0"])]
    result = integrate(rhs, y0, int(config["days"]), float(config["dt"]))
    return {"S": result[:, 0], "E": result[:, 1], "I": result[:, 2],
            "R": result[:, 3], "time": np.arange(int(config["days"]) + 1)}


def run_latent_period_comparison(base_config, path, factors=(0.0, 0.5, 1.0)):
    """Compare epidemic outcomes with and without infectiousness during the incubation period."""
    population = float(base_config["N"])
    lines = ["Latent-period infectiousness comparison (SEIR)", "",
             f"{'latent_factor':<15}{'peak_I':>12}{'peak_day':>10}{'final_R':>12}"
             f"{'total_infected':>17}"]
    rows = []
    for factor in factors:
        result = simulate_latent_infectiousness(base_config, factor)
        metrics = epidemic_metrics(result, population)
        rows.append((factor, metrics))
        lines.append(f"{factor:<15.2f}{metrics['peak_infected']:>12.2f}"
                     f"{metrics['peak_day']:>10.0f}{metrics['final_size']:>12.2f}"
                     f"{metrics['total_infected']:>17.2f}")
    lines.append("")
    lines.append("latent_factor 0.0: exposed individuals are not infectious (standard SEIR).")
    lines.append("latent_factor > 0: exposed individuals transmit at that relative weight.")
    write_text_file("\n".join(lines), path)
    return rows


def run_spatial_isolation_strategies(base_config, seeds, csv_path=None):
    """Compare spatial epidemic outcomes across isolation strategies and random seeds."""
    strategies = {
        "no_isolation": {"v1": 0.0, "v2": 0.0},
        "exposed_isolation": {"v1": base_config["v1"], "v2": 0.0},
        "infectious_isolation": {"v1": 0.0, "v2": base_config["v2"]},
        "both_isolation": {"v1": base_config["v1"], "v2": base_config["v2"]},
    }
    rows = []
    for name, overrides in strategies.items():
        for seed in seeds:
            cfg = dict(base_config)
            cfg.update(overrides)
            cfg["seed"] = seed
            model = SpatialBrownianModel(cfg)
            history = model.run_simulation()
            rows.append({
                "strategy": name,
                "seed": seed,
                "peak_infected": float(history["I"].max()),
                "final_recovered": float(history["R"][-1]),
                "total_infected": float(cfg["num_individuals"] - history["S"][-1]),
                "peak_isolated": float(history["isolated"].max()),
            })
            logger.info("Spatial strategy %s seed %s done", name, seed)
    table = pd.DataFrame(rows)
    aggregated = (table.groupby("strategy", sort=False)
                  .mean(numeric_only=True).reset_index().drop(columns="seed"))
    if csv_path:
        save_csv(aggregated, csv_path)
    return aggregated
