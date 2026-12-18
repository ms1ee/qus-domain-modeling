"""Sensitivity analysis, prediction error metrics, latent-period and isolation comparisons."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel
from models.spatial_brownian_model import IsolationStrategy, SpatialBrownianModel
from parameter_estimation import FitReport

logger = logging.getLogger(__name__)

ISOLATION_PRESETS: Dict[str, IsolationStrategy] = {
    "no_isolation": IsolationStrategy(0.0, 0.0, 14),
    "default_strategy": IsolationStrategy(1.0 / 5.0, 1.0 / 3.0, 14),
    "weak_isolation": IsolationStrategy(1.0 / 20.0, 1.0 / 15.0, 14),
}


@dataclass
class EvaluationMetric:
    """MSE and MAE of one model prediction against one observed variable."""

    model_name: str
    variable: str
    mse: float
    mae: float


@dataclass
class LatentPeriodComparison:
    """Peak and final-size comparison with and without latent infectiousness."""

    peak_infected_with_latent: float
    peak_infected_without_latent: float
    peak_day_with_latent: float
    peak_day_without_latent: float
    final_attack_with_latent: float
    final_attack_without_latent: float


# ---------------------------------------------------------------------------
# Prediction error
# ---------------------------------------------------------------------------
def compute_error_metrics(observed: Sequence[float], predicted: Sequence[float]) -> Tuple[float, float]:
    """Return (MSE, MAE) over finite paired values."""
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted series must have the same shape")
    mask = np.isfinite(obs) & np.isfinite(pred)
    if not mask.any():
        return float("nan"), float("nan")
    diff = pred[mask] - obs[mask]
    return float(np.mean(diff ** 2)), float(np.mean(np.abs(diff)))


def evaluate_model_predictions(
    observed: Dict[str, np.ndarray], reports: Dict[str, FitReport]
) -> List[EvaluationMetric]:
    """Compare each fitted model's predictions with the observed data."""
    specs = [
        ("SI", "I", "C", "cumulative confirmed (C)"),
        ("SIR", "I", "I", "active infected (I)"),
        ("SIR", "R", "R", "removed (R)"),
        ("SEIR", "I", "I", "active infected (I)"),
        ("SEIR", "R", "R", "removed (R)"),
    ]
    metrics: List[EvaluationMetric] = []
    for model_name, pred_key, obs_key, label in specs:
        report = reports.get(model_name)
        if report is None or pred_key not in report.predictions:
            metrics.append(EvaluationMetric(model_name, label, float("nan"), float("nan")))
            continue
        mse, mae = compute_error_metrics(observed[obs_key], report.predictions[pred_key])
        metrics.append(EvaluationMetric(model_name, label, mse, mae))
    return metrics


def rank_models_by_variable(metrics: Sequence[EvaluationMetric], variable_prefix: str) -> List[EvaluationMetric]:
    """Sort metrics whose variable label starts with a prefix by MSE (ascending)."""
    selected = [m for m in metrics if m.variable.startswith(variable_prefix) and np.isfinite(m.mse)]
    return sorted(selected, key=lambda m: m.mse)


def write_model_comparison(path: Union[str, Path], metrics: Sequence[EvaluationMetric]) -> Path:
    """Write the model comparison table and ranking conclusions."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "Model prediction accuracy comparison",
        f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
        "",
        f"{'model':<8}{'variable':<28}{'MSE':>22}{'MAE':>22}",
    ]
    for m in metrics:
        lines.append(f"{m.model_name:<8}{m.variable:<28}{m.mse:>22.4f}{m.mae:>22.4f}")
    lines.append("")
    lines.append("Conclusions")
    for prefix in ("active infected", "removed"):
        ranked = rank_models_by_variable(metrics, prefix)
        if len(ranked) >= 1:
            best = ranked[0]
            lines.append(f"  Best model for {prefix}: {best.model_name} (MSE={best.mse:.4f})")
        else:
            lines.append(f"  No valid predictions for {prefix}")
    lines.append(
        "  SI is fitted to cumulative cases and is therefore compared on C only."
    )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# Sensitivity analysis
# ---------------------------------------------------------------------------
def _seir_metrics(config: Dict[str, Any]) -> Dict[str, float]:
    """Run the SEIR model and extract summary metrics."""
    model = SEIRModel(config)
    result = model.run_simulation()
    infected = np.asarray(result["I"])
    peak_idx = int(np.argmax(infected))
    return {
        "basic_reproduction_number": float(result["R0_basic"]),
        "peak_infected": float(infected[peak_idx]),
        "peak_day": float(result["time"][peak_idx]),
        "final_attack_rate": float(np.asarray(result["R"])[-1] / model.N),
    }


def run_sensitivity_analysis(
    base_config: Dict[str, Any],
    parameters: Sequence[str] = ("beta", "sigma", "gamma", "r"),
    variations: Sequence[float] = (-0.2, -0.1, 0.1, 0.2),
) -> List[Dict[str, Any]]:
    """One-at-a-time sensitivity of SEIR outputs to relative parameter changes."""
    base_metrics = _seir_metrics(base_config)
    rows: List[Dict[str, Any]] = [
        {"parameter": "baseline", "variation_percent": 0.0,
         "parameter_value": float("nan"), **base_metrics,
         "peak_change_percent": 0.0, "attack_change_percent": 0.0}
    ]
    for name in parameters:
        if name not in base_config or base_config[name] is None:
            logger.warning("Parameter '%s' not found in SEIR configuration", name)
            continue
        base_value = float(base_config[name])
        for variation in variations:
            cfg = dict(base_config)
            value = base_value * (1.0 + variation)
            cfg[name] = value
            try:
                metrics = _seir_metrics(cfg)
            except ValueError as exc:
                logger.warning("Sensitivity run skipped for %s=%g: %s", name, value, exc)
                continue
            peak_change = 100.0 * (metrics["peak_infected"] / base_metrics["peak_infected"] - 1.0)
            attack_change = 100.0 * (
                metrics["final_attack_rate"] / base_metrics["final_attack_rate"] - 1.0
            ) if base_metrics["final_attack_rate"] > 0 else float("nan")
            rows.append({
                "parameter": name,
                "variation_percent": variation * 100.0,
                "parameter_value": value,
                **metrics,
                "peak_change_percent": peak_change,
                "attack_change_percent": attack_change,
            })
    return rows


def compute_elasticities(rows: Sequence[Dict[str, Any]], metric: str = "peak_infected") -> Dict[str, float]:
    """Elasticity of a metric with respect to each parameter (largest positive variation)."""
    base = next(r for r in rows if r["parameter"] == "baseline")
    if base[metric] == 0:
        return {}
    elasticities: Dict[str, float] = {}
    names = sorted({r["parameter"] for r in rows} - {"baseline"})
    for name in names:
        candidates = [r for r in rows if r["parameter"] == name and r["variation_percent"] > 0]
        if not candidates:
            continue
        row = max(candidates, key=lambda r: r["variation_percent"])
        relative_change = row["variation_percent"] / 100.0
        elasticities[name] = ((row[metric] / base[metric]) - 1.0) / relative_change
    return elasticities


def write_sensitivity_outputs(
    rows: Sequence[Dict[str, Any]], csv_path: Union[str, Path], summary_path: Union[str, Path]
) -> Tuple[Path, Path]:
    """Write the sensitivity CSV and a text summary with elasticity ranking."""
    csv_path = Path(csv_path)
    summary_path = Path(summary_path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    frame = pd.DataFrame(list(rows))
    frame.to_csv(csv_path, index=False, float_format="%.6g")
    elasticities = compute_elasticities(rows)
    lines = [
        "Sensitivity analysis summary (SEIR model)",
        f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
        "Elasticity = relative change of peak infected / relative parameter change",
        "",
    ]
    for name, value in sorted(elasticities.items(), key=lambda kv: -abs(kv[1])):
        lines.append(f"  {name:<8s} elasticity of peak infected = {value:+.4f}")
    if elasticities:
        most = max(elasticities, key=lambda k: abs(elasticities[k]))
        lines.append("")
        lines.append(f"Most influential parameter on peak infected: {most}")
    summary_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return csv_path, summary_path


# ---------------------------------------------------------------------------
# Latent-period infectiousness
# ---------------------------------------------------------------------------
def compare_latent_infectiousness(base_config: Dict[str, Any]) -> LatentPeriodComparison:
    """Compare SEIR outcomes when exposed individuals are not / are infectious."""
    without_cfg = dict(base_config, exposed_infectiousness=0.0)
    with_cfg = dict(base_config, exposed_infectiousness=1.0)
    outcomes = []
    for cfg in (with_cfg, without_cfg):
        model = SEIRModel(cfg)
        result = model.run_simulation()
        infected = np.asarray(result["I"])
        idx = int(np.argmax(infected))
        outcomes.append((
            float(infected[idx]), float(result["time"][idx]),
            float(np.asarray(result["R"])[-1] / model.N),
        ))
    (peak_w, day_w, attack_w), (peak_wo, day_wo, attack_wo) = outcomes
    return LatentPeriodComparison(peak_w, peak_wo, day_w, day_wo, attack_w, attack_wo)


def write_latent_comparison(path: Union[str, Path], comp: LatentPeriodComparison) -> Path:
    """Write the latent-period comparison report."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "Latent-period infectiousness comparison (SEIR)",
        f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}",
        "",
        f"{'quantity':<28}{'with latent infectiousness':>30}{'without latent infectiousness':>32}",
        f"{'peak infected':<28}{comp.peak_infected_with_latent:>30.2f}{comp.peak_infected_without_latent:>32.2f}",
        f"{'peak day':<28}{comp.peak_day_with_latent:>30.1f}{comp.peak_day_without_latent:>32.1f}",
        f"{'final attack rate':<28}{comp.final_attack_with_latent:>30.4f}{comp.final_attack_without_latent:>32.4f}",
        "",
    ]
    if comp.peak_infected_without_latent > 0:
        change = 100.0 * (comp.peak_infected_with_latent / comp.peak_infected_without_latent - 1.0)
        lines.append(f"Peak infected change when exposed individuals are infectious: {change:+.2f}%")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# Spatial isolation strategy comparison
# ---------------------------------------------------------------------------
def run_spatial_comparison(
    base_config: Dict[str, Any],
    presets: Optional[Dict[str, IsolationStrategy]] = None,
    repeats: int = 2,
) -> Dict[str, Dict[str, Any]]:
    """Run the spatial model under each isolation strategy and average the outcomes."""
    presets = presets or ISOLATION_PRESETS
    base_seed = int(base_config.get("seed", 42) or 42)
    summary: Dict[str, Dict[str, Any]] = {}
    for name, strategy in presets.items():
        peaks, peak_days, ever_infected, isolated_peaks = [], [], [], []
        first_result: Optional[Dict[str, Any]] = None
        for rep in range(repeats):
            cfg = dict(base_config)
            cfg.update(strategy.to_config())
            cfg["seed"] = base_seed + rep
            result = SpatialBrownianModel(cfg).run_simulation()
            if first_result is None:
                first_result = result
            infected = np.asarray(result["I"])
            idx = int(np.argmax(infected))
            peaks.append(float(infected[idx]))
            peak_days.append(float(result["time"][idx]))
            total = float(cfg["num_individuals"])
            ever_infected.append(total - float(np.asarray(result["S"])[-1]))
            isolated_peaks.append(float(np.max(np.asarray(result["isolated"]))))
        summary[name] = {
            "peak_infected_mean": float(np.mean(peaks)),
            "peak_day_mean": float(np.mean(peak_days)),
            "ever_infected_mean": float(np.mean(ever_infected)),
            "peak_isolated_mean": float(np.mean(isolated_peaks)),
            "first_result": first_result,
        }
    return summary
