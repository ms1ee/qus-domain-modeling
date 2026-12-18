"""Model evaluation: prediction accuracy, sensitivity analysis, latent-period comparison
and isolation-strategy comparison for the spatial model.

All functions write their result files and return summary lines for the report.
"""

import logging
import math
from pathlib import Path
from typing import Callable, Dict, List, Sequence, Tuple

import numpy as np
import pandas as pd

from config import SEIR_DEFAULTS, SIR_DEFAULTS
from models.seir_model import SEIRModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel
from parameter_estimation import compute_metrics

logger = logging.getLogger(__name__)

SENSITIVITY_FACTORS = (0.8, 0.9, 1.0, 1.1, 1.2)


def _write_lines(path, lines: Sequence[str]) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return path


def compare_model_predictions(estimation: Dict, output_path) -> List[str]:
    """Compare fitted models (and a persistence baseline) by MSE and MAE on I and R.

    The comparison is in-sample: every model is fitted to the full observed series.
    """
    observed = estimation["observed"]
    I_obs = observed["I"]
    R_obs = observed["R"]
    predictions: Dict[str, Dict] = {}
    for name in ("SI", "SIR", "SEIR"):
        block = estimation.get(name)
        if block is None:
            continue
        predictions[name] = {"I": block["predictions"]["I"], "R": block["predictions"].get("R")}
    predictions["Persistence baseline"] = {
        "I": np.concatenate([[I_obs[0]], I_obs[:-1]]),
        "R": np.concatenate([[R_obs[0]], R_obs[:-1]]),
    }

    table: Dict[str, Dict[str, float]] = {}
    for name, pred in predictions.items():
        row: Dict[str, float] = {}
        m_i = compute_metrics(I_obs, pred["I"])
        row["I_MSE"], row["I_MAE"] = m_i["mse"], m_i["mae"]
        if pred["R"] is not None:
            m_r = compute_metrics(R_obs, pred["R"])
            row["R_MSE"], row["R_MAE"] = m_r["mse"], m_r["mae"]
        table[name] = row

    ranking = sorted(
        table,
        key=lambda k: table[k]["I_MSE"] if math.isfinite(table[k]["I_MSE"]) else math.inf,
    )
    lines = [
        "Model prediction accuracy (in-sample, daily series)",
        "Model | I_MSE | I_MAE | R_MSE | R_MAE",
    ]
    for name in table:
        row = table[name]
        r_mse = f"{row['R_MSE']:.4g}" if "R_MSE" in row else "n/a"
        r_mae = f"{row['R_MAE']:.4g}" if "R_MAE" in row else "n/a"
        lines.append(f"{name} | {row['I_MSE']:.4g} | {row['I_MAE']:.4g} | {r_mse} | {r_mae}")
    lines.append("")
    lines.append("Ranking by infectious-count MSE (best first): " + " > ".join(ranking))
    _write_lines(output_path, lines)
    logger.info("model comparison written to %s", output_path)
    return lines


def _outcomes(time, S, I, R, N: float, basic_r0: float) -> Dict[str, float]:
    """Summary outcomes of one simulation."""
    idx = int(np.argmax(I))
    return {
        "peak_infected": float(I[idx]),
        "peak_day": float(time[idx]),
        "final_recovered": float(R[-1]),
        "total_infected": float(N - S[-1]),
        "basic_R0": float(basic_r0),
    }


def _run_seir(config: Dict) -> Dict[str, float]:
    model = SEIRModel(config)
    res = model.run_simulation()
    return _outcomes(res["time"], res["S"], res["I"], res["R"], model.N, res["R0_basic"])


def _run_sir(config: Dict) -> Dict[str, float]:
    model = SIRModel(config)
    res = model.run_simulation()
    time = np.arange(len(res["S"]), dtype=float)
    return _outcomes(time, res["S"], res["I"], res["R"], model.N, model.basic_reproduction_number)


def _elasticity(value: float, base: float, factor: float) -> float:
    """Relative output change per relative parameter change."""
    if factor == 1.0 or base == 0:
        return float("nan")
    return ((value - base) / base) / (factor - 1.0)


def run_sensitivity_analysis(csv_path, summary_path) -> List[str]:
    """One-at-a-time sensitivity analysis of the SEIR and SIR models.

    Each parameter is scaled by SENSITIVITY_FACTORS; outcomes (peak, final size, R0)
    and elasticities relative to the baseline are written to CSV.
    """
    models: Tuple = (
        ("SEIR", SEIR_DEFAULTS, ("beta", "sigma", "gamma", "r"), _run_seir),
        ("SIR", SIR_DEFAULTS, ("beta", "gamma"), _run_sir),
    )
    rows = []
    for model_name, defaults, parameters, runner in models:
        base = runner(dict(defaults))
        for param in parameters:
            for factor in SENSITIVITY_FACTORS:
                config = dict(defaults)
                config[param] = defaults[param] * factor
                try:
                    out = runner(config)
                except ValueError as exc:
                    logger.warning("sensitivity case %s %s x%.2f skipped: %s",
                                   model_name, param, factor, exc)
                    continue
                row = {"model": model_name, "parameter": param, "factor": factor,
                       "value": config[param]}
                row.update(out)
                row["elasticity_peak"] = _elasticity(out["peak_infected"], base["peak_infected"], factor)
                row["elasticity_final"] = _elasticity(out["final_recovered"], base["final_recovered"], factor)
                rows.append(row)

    df = pd.DataFrame(rows)
    csv_path = Path(csv_path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(csv_path, index=False, float_format="%.6g")
    logger.info("sensitivity data written to %s", csv_path)

    lines = ["Sensitivity analysis (one-at-a-time, factors 0.8 to 1.2)",
             "Mean absolute elasticity of the peak infectious count and final size:"]
    for model_name, _, parameters, _ in models:
        subset = df[(df["model"] == model_name) & (df["factor"] != 1.0)]
        if subset.empty:
            lines.append(f"{model_name}: no valid cases")
            continue
        ranking = []
        for param in parameters:
            part = subset[subset["parameter"] == param]
            peak_e = float(np.nanmean(np.abs(part["elasticity_peak"]))) if len(part) else float("nan")
            final_e = float(np.nanmean(np.abs(part["elasticity_final"]))) if len(part) else float("nan")
            ranking.append((param, peak_e, final_e))
        lines.append(f"{model_name}:")
        for param, peak_e, final_e in sorted(
            ranking, key=lambda t: t[1] if math.isfinite(t[1]) else -1.0, reverse=True
        ):
            lines.append(f"  {param}: peak elasticity={peak_e:.4g}, final-size elasticity={final_e:.4g}")
    base_seir = _run_seir(dict(SEIR_DEFAULTS))
    lines.append(f"Baseline SEIR: R0={base_seir['basic_R0']:.3g}, "
                 f"peak infected={base_seir['peak_infected']:.1f} on day {base_seir['peak_day']:.0f}")
    _write_lines(summary_path, lines)
    return lines


def run_latent_period_comparison(output_path, epsilons: Sequence[float] = (0.0, 0.5, 1.0)) -> List[str]:
    """Compare SEIR models without (epsilon=0) and with infectiousness during incubation."""
    rows = []
    for eps in epsilons:
        config = dict(SEIR_DEFAULTS)
        config["epsilon"] = float(eps)
        rows.append((eps, _run_seir(config)))
    baseline = rows[0][1]
    lines = ["Comparison of SEIR models with and without incubation-period infectiousness",
             "epsilon = relative infectiousness of exposed individuals (0 = not infectious)",
             "epsilon | basic R0 | peak infected | peak day | final size | total infected"
             " | change in total infected vs epsilon=0"]
    for eps, out in rows:
        change = 0.0 if baseline["total_infected"] == 0 else (
            (out["total_infected"] - baseline["total_infected"]) / baseline["total_infected"] * 100.0
        )
        lines.append(
            f"{eps:.2f} | {out['basic_R0']:.3f} | {out['peak_infected']:.1f} | "
            f"{out['peak_day']:.0f} | {out['final_recovered']:.1f} | "
            f"{out['total_infected']:.1f} | {change:+.2f}%"
        )
    lines.append("")
    lines.append("Conclusion: infectiousness during the incubation period raises the basic "
                 "reproduction number and accelerates the epidemic.")
    _write_lines(output_path, lines)
    logger.info("latent period comparison written to %s", output_path)
    return lines


def run_isolation_strategy_comparison(spatial_config: Dict, output_path) -> Tuple[List[str], Dict[str, Dict]]:
    """Run the spatial model under several isolation strategies with the same seed.

    Returns the summary lines and the outcomes per strategy.
    """
    strategies = {
        "No isolation (v1=0, v2=0)": {"v1": 0.0, "v2": 0.0},
        "Default isolation (v1=1/5, v2=1/3, 14 days)": {},
        "Strong isolation (v1=0.5, v2=0.5, 14 days)": {"v1": 0.5, "v2": 0.5},
    }
    outcomes: Dict[str, Dict] = {}
    for label, overrides in strategies.items():
        config = dict(spatial_config)
        config.update(overrides)
        model = SpatialBrownianModel(config)
        res = model.run_simulation()
        idx = int(np.argmax(res["I"]))
        outcomes[label] = {
            "peak_infected": float(res["I"][idx]),
            "peak_day": float(res["time"][idx]),
            "total_infected": float(model.num_individuals - res["S"][-1]),
            "max_isolated": float(res["isolated"].max()),
        }
    lines = ["Spatial model: inhibition effect of isolation strategies",
             "Strategy | peak infected | peak day | total infected | max isolated"]
    for label, out in outcomes.items():
        lines.append(
            f"{label} | {out['peak_infected']:.0f} | {out['peak_day']:.0f} | "
            f"{out['total_infected']:.0f} | {out['max_isolated']:.0f}"
        )
    base = outcomes["No isolation (v1=0, v2=0)"]
    default = outcomes["Default isolation (v1=1/5, v2=1/3, 14 days)"]
    if base["total_infected"] > 0:
        reduction = (1 - default["total_infected"] / base["total_infected"]) * 100
        lines.append(f"Default isolation reduces total infections by {reduction:.1f}% relative to no isolation.")
    _write_lines(output_path, lines)
    logger.info("isolation strategy comparison written to %s", output_path)
    return lines, outcomes
