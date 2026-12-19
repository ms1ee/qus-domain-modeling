"""Model evaluation: prediction errors, sensitivity, and latent-period studies."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from models.numerics import require_nonnegative
from models.seir_model import SEIRModel
from reporting import write_lines


@dataclass
class PredictionEvaluation:
    """Prediction accuracy of one model against observations."""
    model_name: str
    mse: float
    mae: float


@dataclass
class LatentPeriodComparison:
    """Epidemic peak under one latent-period assumption."""
    scenario: str
    with_infectiousness: bool
    epsilon: float
    peak_infected: float
    peak_day: int
    final_recovered: float


def compute_mse_mae(observed, predicted):
    """Return (MSE, MAE) for two equal-length arrays."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape or obs.size == 0:
        raise ValueError("observed and predicted must be non-empty arrays of equal shape")
    if not (np.all(np.isfinite(obs)) and np.all(np.isfinite(pred))):
        raise ValueError("observed and predicted must contain only finite values")
    diff = pred - obs
    return float(np.mean(diff ** 2)), float(np.mean(np.abs(diff)))


def evaluate_prediction(model_name, observed, predicted, keys=("I", "R")):
    """Compute MSE and MAE over the concatenated compartments in ``keys``."""
    obs = np.concatenate([np.asarray(observed[k], dtype=float) for k in keys])
    pred = np.concatenate([np.asarray(predicted[k], dtype=float) for k in keys])
    mse, mae = compute_mse_mae(obs, pred)
    return PredictionEvaluation(model_name, mse, mae)


def write_model_comparison(path, evaluations, notes=None):
    """Write the prediction-accuracy table, ranked by MSE."""
    lines = ["Model comparison (prediction accuracy on I and R)", "=" * 50,
             f"{'Model':<12}{'MSE':>18}{'MAE':>18}"]
    for ev in sorted(evaluations, key=lambda e: e.mse):
        lines.append(f"{ev.model_name:<12}{ev.mse:>18.6g}{ev.mae:>18.6g}")
    if evaluations:
        best = min(evaluations, key=lambda e: e.mse)
        lines.extend(["", f"Best model by MSE: {best.model_name}"])
    for note in notes or []:
        lines.append(note)
    return write_lines(path, lines)


def peak_metrics(output: dict) -> dict:
    """Peak infected, peak day, and final recovered count of a simulation."""
    infected = np.asarray(output["I"], dtype=float)
    peak_day = int(np.argmax(infected))
    return {
        "peak_infected": float(infected[peak_day]),
        "peak_day": peak_day,
        "final_recovered": float(np.asarray(output["R"], dtype=float)[-1]),
    }


def _pct_change(new, old) -> float:
    """Percentage change from ``old`` to ``new`` (0 when old is zero)."""
    if old == 0:
        return 0.0
    return 100.0 * (new - old) / old


def run_sensitivity_analysis(base_config: dict, perturbation: float = 0.1,
                             parameters=("beta", "sigma", "gamma")) -> pd.DataFrame:
    """Perturb each parameter by +/- ``perturbation`` and record output changes."""
    if not 0.0 < perturbation < 1.0:
        raise ValueError("perturbation must lie strictly between 0 and 1")
    base_out = SEIRModel(base_config).run_simulation()
    base = peak_metrics(base_out)
    rows = [{
        "parameter": "baseline",
        "perturbation_ratio": 0.0,
        "parameter_value": float("nan"),
        "peak_infected": base["peak_infected"],
        "peak_day": base["peak_day"],
        "final_recovered": base["final_recovered"],
        "basic_reproduction_number": base_out["R0_basic"],
        "peak_change_pct": 0.0,
        "final_recovered_change_pct": 0.0,
    }]
    for name in parameters:
        if name not in base_config:
            raise ValueError(f"unknown parameter '{name}'")
        for ratio in (-perturbation, perturbation):
            cfg = dict(base_config)
            cfg[name] = base_config[name] * (1.0 + ratio)
            out = SEIRModel(cfg).run_simulation()
            metrics = peak_metrics(out)
            rows.append({
                "parameter": name,
                "perturbation_ratio": ratio,
                "parameter_value": cfg[name],
                "peak_infected": metrics["peak_infected"],
                "peak_day": metrics["peak_day"],
                "final_recovered": metrics["final_recovered"],
                "basic_reproduction_number": out["R0_basic"],
                "peak_change_pct": _pct_change(metrics["peak_infected"], base["peak_infected"]),
                "final_recovered_change_pct": _pct_change(metrics["final_recovered"],
                                                          base["final_recovered"]),
            })
    return pd.DataFrame(rows)


def summarize_sensitivity(df: pd.DataFrame) -> list:
    """Summarise mean absolute output changes per parameter (and scenario)."""
    work = df[df["parameter"] != "baseline"].copy()
    work["abs_peak"] = work["peak_change_pct"].abs()
    work["abs_final"] = work["final_recovered_change_pct"].abs()
    group_cols = ["scenario", "parameter"] if "scenario" in work.columns else ["parameter"]
    grouped = work.groupby(group_cols)[["abs_peak", "abs_final"]].mean().reset_index()
    lines = ["Sensitivity analysis summary", "=" * 40,
             "Values are mean absolute changes over the +/- perturbations."]
    scenario_names = grouped["scenario"].unique() if "scenario" in grouped.columns else [None]
    for scenario in scenario_names:
        subset = grouped if scenario is None else grouped[grouped["scenario"] == scenario]
        subset = subset.sort_values("abs_final", ascending=False)
        if scenario is not None:
            lines.extend(["", f"Scenario: {scenario}"])
        for _, row in subset.iterrows():
            lines.append(f"  {row['parameter']}: mean |peak change| = {row['abs_peak']:.3f}%, "
                         f"mean |final recovered change| = {row['abs_final']:.3f}%")
        if not subset.empty:
            lines.append(f"  most influential on final size: {subset.iloc[0]['parameter']}")
    return lines


def write_sensitivity_outputs(df: pd.DataFrame, csv_path, summary_path):
    """Write the sensitivity table (CSV) and its textual summary."""
    csv_path = str(csv_path)
    df.to_csv(csv_path, index=False)
    write_lines(summary_path, summarize_sensitivity(df))
    return csv_path


def latent_period_comparison(scenarios: dict, epsilon_with: float = 1.0) -> list:
    """Compare SEIR peaks with and without infectiousness during incubation."""
    eps = require_nonnegative("epsilon_with", epsilon_with)
    results = []
    for name, cfg in scenarios.items():
        for with_infectiousness in (False, True):
            run_cfg = dict(cfg)
            run_cfg["epsilon"] = eps if with_infectiousness else 0.0
            out = SEIRModel(run_cfg).run_simulation()
            metrics = peak_metrics(out)
            results.append(LatentPeriodComparison(
                scenario=name,
                with_infectiousness=with_infectiousness,
                epsilon=run_cfg["epsilon"],
                peak_infected=metrics["peak_infected"],
                peak_day=metrics["peak_day"],
                final_recovered=metrics["final_recovered"],
            ))
    return results


def write_latent_period_comparison(path, comparisons):
    """Write the latent-period comparison table with peak differences."""
    lines = ["Latent period infectiousness comparison", "=" * 50]
    for item in comparisons:
        label = "with incubation infectiousness" if item.with_infectiousness \
            else "without incubation infectiousness"
        lines.append(f"[{item.scenario}] {label} (epsilon={item.epsilon:.3f}): "
                     f"peak infected={item.peak_infected:.2f} on day {item.peak_day}, "
                     f"final recovered={item.final_recovered:.2f}")
    scenarios = []
    for item in comparisons:
        if item.scenario not in scenarios:
            scenarios.append(item.scenario)
    lines.append("")
    for scenario in scenarios:
        without = [c for c in comparisons if c.scenario == scenario and not c.with_infectiousness]
        with_inf = [c for c in comparisons if c.scenario == scenario and c.with_infectiousness]
        if without and with_inf:
            diff = with_inf[0].peak_infected - without[0].peak_infected
            lines.append(f"[{scenario}] peak difference (with - without) = {diff:.2f}")
    return write_lines(path, lines)
