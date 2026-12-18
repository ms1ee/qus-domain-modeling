"""Model evaluation: sensitivity analysis, prediction-error comparison,
latent-period infectiousness study and spatial isolation strategy analysis."""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel

LOGGER = logging.getLogger(__name__)

SIR_BASE = {
    "N": 10000, "beta": 0.05, "gamma": 0.1, "S0": 9999, "I0": 1, "R0": 0,
    "days": 100, "dt": 0.1,
}
SEIR_BASE = {
    "N": 10000, "beta": 0.03, "sigma": 0.1, "gamma": 0.1, "r": 20.0,
    "E0": 0, "I0": 1, "R0": 0, "days": 160, "dt": 1.0, "latent_infectiousness": 0.0,
}
SENSITIVITY_FACTORS = (0.8, 0.9, 1.0, 1.1, 1.2)
SENSITIVITY_COLUMNS = [
    "model", "parameter", "factor", "parameter_value", "peak_infected", "peak_day",
    "final_size", "basic_R0", "peak_sensitivity", "final_size_sensitivity",
]
ISOLATION_STRATEGIES = {
    "no_isolation": {"v1": 0.0, "v2": 0.0},
    "exposed_only": {"v1": 1.0 / 5.0, "v2": 0.0},
    "infectious_only": {"v1": 0.0, "v2": 1.0 / 3.0},
    "both": {"v1": 1.0 / 5.0, "v2": 1.0 / 3.0},
}


def _relative(value, base):
    """Relative change (value - base) / base, NaN when the base is zero."""
    if base == 0 or not np.isfinite(base):
        return float("nan")
    return (value - base) / base


def _epidemic_metrics(sim, population, basic_r0):
    infected = np.asarray(sim["I"], dtype=float)
    peak_idx = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[peak_idx]),
        "peak_day": peak_idx,
        "final_size": float(sim["R"][-1] / population),
        "basic_R0": float(basic_r0),
    }


def _run_sir(cfg):
    model = SIRModel(cfg)
    sim = model.run_simulation()
    return _epidemic_metrics(sim, model.N, model.basic_reproduction_number)


def _run_seir(cfg):
    model = SEIRModel(cfg)
    sim = model.run_simulation()
    return _epidemic_metrics(sim, model.N, model.R0_basic)


# ------------------------------------------------------------- sensitivity
def _sensitivity_rows(model_name, base_cfg, parameters, runner):
    base = runner(base_cfg)
    rows = []
    for param in parameters:
        base_value = float(base_cfg[param])
        for factor in SENSITIVITY_FACTORS:
            cfg = dict(base_cfg)
            cfg[param] = base_value * factor
            try:
                metrics = base if factor == 1.0 else runner(cfg)
            except ValueError as exc:
                LOGGER.warning("sensitivity run %s %s x%.2f skipped: %s",
                               model_name, param, factor, exc)
                continue
            if factor == 1.0:
                peak_sens, final_sens = 0.0, 0.0
            else:
                param_change = factor - 1.0
                peak_sens = _relative(metrics["peak_infected"], base["peak_infected"]) / param_change
                final_sens = _relative(metrics["final_size"], base["final_size"]) / param_change
            rows.append([
                model_name, param, factor, cfg[param], metrics["peak_infected"],
                metrics["peak_day"], metrics["final_size"], metrics["basic_R0"],
                peak_sens, final_sens,
            ])
    return rows


def run_sensitivity_analysis(csv_path, summary_path=None) -> pd.DataFrame:
    """One-at-a-time sensitivity of peak size and final epidemic size.

    Each parameter is scaled by SENSITIVITY_FACTORS. The sensitivity index is
    the relative output change divided by the relative parameter change.
    """
    rows = []
    rows.extend(_sensitivity_rows("SIR", SIR_BASE, ["beta", "gamma"], _run_sir))
    rows.extend(_sensitivity_rows("SEIR", SEIR_BASE, ["beta", "sigma", "gamma", "r"], _run_seir))
    df = pd.DataFrame(rows, columns=SENSITIVITY_COLUMNS)
    csv_path = Path(csv_path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(csv_path, index=False, float_format="%.6g")

    if summary_path is not None:
        write_sensitivity_summary(df, summary_path)
    return df


def write_sensitivity_summary(df: pd.DataFrame, path) -> Path:
    """Rank parameters by the mean absolute final-size sensitivity index."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    perturbed = df[df["factor"] != 1.0].copy()
    ranking = (
        perturbed.assign(abs_final=perturbed["final_size_sensitivity"].abs())
        .groupby(["model", "parameter"])["abs_final"]
        .mean()
        .sort_values(ascending=False)
    )
    lines = ["Sensitivity analysis summary", "=" * 28, "",
             "Ranking by mean |final size sensitivity index| (most influential first):"]
    for (model, param), value in ranking.items():
        lines.append(f"  {model:5s} {param:6s} {value:.4f}")
    lines.append("")
    lines.append("Interpretation: an index near 1 means a proportional change in the")
    lines.append("parameter produces a proportional change in the final epidemic size.")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


# -------------------------------------------------------- prediction errors
def predict_fitted_models(fits: dict, observed: dict, population: float) -> dict:
    """Simulate each fitted model on the observed time grid."""
    days = len(observed["I"]) - 1
    i0 = max(float(observed["I"][0]), 1.0)
    r0 = max(float(observed["R"][0]), 0.0)
    e0 = max(float(observed["E"][0]), 0.0)
    predictions = {}
    if "SI" in fits:
        beta = fits["SI"]["parameters"]["beta"]
        model = SIModel({"N": population, "beta": beta, "r": 1.0,
                         "S0": population - i0, "I0": i0, "days": days, "dt": 1.0})
        predictions["SI"] = model.run_simulation()["I"]
    if "SIR" in fits:
        p = fits["SIR"]["parameters"]
        model = SIRModel({"N": population, "beta": p["beta"], "gamma": p["gamma"],
                          "S0": population - i0 - r0, "I0": i0, "R0": r0,
                          "days": days, "dt": 0.1})
        predictions["SIR"] = model.run_simulation()["I"]
    if "SEIR" in fits:
        p = fits["SEIR"]["parameters"]
        model = SEIRModel({"N": population, "beta": p["beta"], "sigma": p["sigma"],
                           "gamma": p["gamma"], "r": 1.0,
                           "S0": population - e0 - i0 - r0, "E0": e0, "I0": i0,
                           "R0": r0, "days": days, "dt": 1.0})
        predictions["SEIR"] = model.run_simulation()["I"]
    return predictions


def compare_model_predictions(time, observed_i, predictions: dict, output_path) -> dict:
    """Compute MSE and MAE of each model's predictions against observed I(t)."""
    observed = np.asarray(observed_i, dtype=float)
    metrics = {}
    for name, pred in predictions.items():
        pred = np.asarray(pred, dtype=float)
        n = min(len(pred), len(observed))
        err = pred[:n] - observed[:n]
        metrics[name] = {"MSE": float(np.mean(err ** 2)), "MAE": float(np.mean(np.abs(err)))}
    best = min(metrics, key=lambda k: metrics[k]["MSE"]) if metrics else None

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["Model prediction comparison (observed active cases I(t))", "=" * 56, ""]
    lines.append(f"{'model':8s} {'MSE':>18s} {'MAE':>16s}")
    for name, m in metrics.items():
        lines.append(f"{name:8s} {m['MSE']:18.6g} {m['MAE']:16.6g}")
    lines.append("")
    if best is not None:
        lines.append(f"Best model by MSE: {best}")
    lines.append("Lower MSE/MAE means predictions fit the observed data more closely.")
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return metrics


# -------------------------------------------------------- latent period study
def run_latent_period_comparison(output_path, base_config=None,
                                 levels=(0.0, 0.5, 1.0)) -> list[dict]:
    """Compare SEIR outcomes with different infectiousness during incubation.

    Level 0.0 is the standard model (exposed not infectious); 1.0 means exposed
    individuals transmit as strongly as infectious individuals.
    """
    cfg = dict(SEIR_BASE)
    cfg.update(base_config or {})
    rows = []
    for eps in levels:
        model = SEIRModel({**cfg, "latent_infectiousness": eps})
        sim = model.run_simulation()
        metrics = _epidemic_metrics(sim, model.N, model.R0_basic)
        rows.append({"latent_infectiousness": eps, **metrics})

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["Latent-period infectiousness comparison (SEIR)", "=" * 46, "",
             "latent_infectiousness  peak_infected  peak_day  final_size  basic_R0"]
    for row in rows:
        lines.append(
            f"{row['latent_infectiousness']:21.2f}  {row['peak_infected']:14.3f}  "
            f"{row['peak_day']:8d}  {row['final_size']:10.4f}  {row['basic_R0']:8.4f}"
        )
    if len(rows) >= 2:
        first, last = rows[0], rows[-1]
        lines += [
            "",
            (f"Conclusion: allowing transmission during the incubation period raises the "
             f"basic reproduction number from {first['basic_R0']:.3f} to {last['basic_R0']:.3f} "
             f"and the final epidemic size from {first['final_size']:.4f} to "
             f"{last['final_size']:.4f}."),
        ]
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return rows


# ---------------------------------------------------- spatial isolation study
def run_spatial_isolation_analysis(base_config, csv_path, repeats=2) -> pd.DataFrame:
    """Compare isolation strategies in the spatial model over several seeds."""
    rows = []
    base_seed = base_config.get("seed")
    base_seed = 0 if base_seed is None else int(base_seed)
    for name, strategy in ISOLATION_STRATEGIES.items():
        for rep in range(repeats):
            cfg = {**base_config, **strategy, "seed": base_seed + rep}
            sim = SpatialBrownianModel(cfg).run_simulation()
            population = cfg["num_individuals"]
            rows.append({
                "strategy": name,
                "repeat": rep,
                "v1": strategy["v1"],
                "v2": strategy["v2"],
                "peak_infected": float(sim["I"].max()),
                "peak_day": int(np.argmax(sim["I"])),
                "total_infected": float(population - sim["S"][-1]),
                "final_recovered": float(sim["R"][-1]),
                "mean_isolated": float(np.mean(sim["isolated"])),
            })
    df = pd.DataFrame(rows)
    csv_path = Path(csv_path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(csv_path, index=False, float_format="%.6g")
    summary = df.groupby("strategy", sort=False).mean(numeric_only=True).reset_index()
    return summary
