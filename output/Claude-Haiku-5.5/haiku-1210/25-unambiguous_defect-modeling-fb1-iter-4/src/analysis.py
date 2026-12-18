"""Model evaluation: sensitivity analysis, prediction accuracy and latent-period study."""

from __future__ import annotations

import logging
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Sequence, Tuple, Union

import numpy as np
import pandas as pd

from config import write_text_file
from models.seir_model import SEIRModel

logger = logging.getLogger(__name__)
PathLike = Union[str, Path]


@dataclass
class SensitivityResult:
    """Output metric of the SEIR model for one parameter variation."""

    parameter_name: str
    variation_percent: float
    parameter_value: float
    peak_infected: float
    peak_day: float
    final_size: float


@dataclass
class ModelComparison:
    """Prediction accuracy of one model against observed cumulative cases."""

    model_name: str
    mse: float
    mae: float


@dataclass
class LatentPeriodComparison:
    """SEIR outcome with or without infectiousness during the incubation period."""

    infectious_during_incubation: bool
    peak_infected: float
    peak_day: float
    final_size: float


def peak_information(infected: np.ndarray) -> Tuple[float, int]:
    """Return (peak value, day of the peak) of an infectious series."""
    index = int(np.argmax(infected))
    return float(infected[index]), index


def _seir_metrics(config: Dict[str, object]) -> Dict[str, float]:
    """Run the SEIR model and summarise peak infected and final epidemic size."""
    model = SEIRModel(config)
    result = model.run_simulation()
    peak, day = peak_information(result["I"])
    return {
        "peak_infected": peak,
        "peak_day": float(day),
        "final_size": float(model.N - result["S"][-1]),
    }


def sensitivity_analysis(base_config: Dict[str, object], parameters: Iterable[str],
                         variations: Iterable[float]) -> List[SensitivityResult]:
    """Vary each parameter by the given fractional changes and record the SEIR outputs.

    The first row is the baseline (parameter_name "baseline", variation 0).
    """
    rows: List[SensitivityResult] = []
    base_metrics = _seir_metrics(base_config)
    rows.append(SensitivityResult("baseline", 0.0, float("nan"),
                                  base_metrics["peak_infected"], base_metrics["peak_day"],
                                  base_metrics["final_size"]))
    for name in parameters:
        if name not in base_config:
            raise ValueError(f"unknown sensitivity parameter '{name}'")
        base_value = float(base_config[name])
        for variation in variations:
            config = dict(base_config)
            value = base_value * (1.0 + float(variation))
            config[name] = value
            try:
                metrics = _seir_metrics(config)
            except ValueError as exc:
                logger.warning("Skipping %s variation %.2f: %s", name, variation, exc)
                continue
            rows.append(SensitivityResult(name, 100.0 * float(variation), value,
                                          metrics["peak_infected"], metrics["peak_day"],
                                          metrics["final_size"]))
    logger.info("Sensitivity analysis produced %d rows", len(rows))
    return rows


def write_sensitivity_csv(rows: Sequence[SensitivityResult], path: PathLike) -> Path:
    """Write results/sensitivity_analysis.csv."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    frame = pd.DataFrame([asdict(row) for row in rows])
    frame.to_csv(target, index=False)
    return target


def write_sensitivity_summary(rows: Sequence[SensitivityResult], path: PathLike) -> Path:
    """Write the elasticity summary (relative output change per relative input change)."""
    baseline = next(row for row in rows if row.parameter_name == "baseline")
    names: List[str] = []
    for row in rows:
        if row.parameter_name != "baseline" and row.parameter_name not in names:
            names.append(row.parameter_name)

    summaries = []
    for name in names:
        subset = sorted((r for r in rows if r.parameter_name == name),
                        key=lambda r: r.variation_percent)
        if len(subset) < 2:
            continue
        low, high = subset[0], subset[-1]
        span = (high.variation_percent - low.variation_percent) / 100.0
        peak_elasticity = ((high.peak_infected - low.peak_infected) / baseline.peak_infected
                           / span) if baseline.peak_infected else float("nan")
        size_elasticity = ((high.final_size - low.final_size) / baseline.final_size
                           / span) if baseline.final_size else float("nan")
        summaries.append((name, peak_elasticity, size_elasticity))
    summaries.sort(key=lambda item: abs(item[1]) if np.isfinite(item[1]) else 0.0,
                   reverse=True)

    lines = [
        "Sensitivity analysis summary (SEIR model)",
        "=" * 60,
        f"Baseline peak infected = {baseline.peak_infected:.2f} "
        f"on day {baseline.peak_day:.0f}",
        f"Baseline final size = {baseline.final_size:.2f}",
        "",
        "Elasticity = (relative change of output) / (relative change of parameter),",
        "estimated by a central difference over the extreme variations.",
        "",
        f"{'parameter':<12}{'peak_elasticity':>18}{'final_size_elasticity':>24}",
    ]
    for name, peak_e, size_e in summaries:
        lines.append(f"{name:<12}{peak_e:>18.4f}{size_e:>24.4f}")
    if summaries:
        lines.append("")
        lines.append(f"Most influential parameter on peak infected: {summaries[0][0]}")
    return write_text_file(path, "\n".join(lines) + "\n")


def compute_accuracy(observed: Sequence[float],
                     predictions: Dict[str, Sequence[float]]) -> List[ModelComparison]:
    """MSE and MAE of each prediction series against the observed series."""
    truth = np.asarray(observed, dtype=float)
    comparisons = []
    for name, prediction in predictions.items():
        pred = np.asarray(prediction, dtype=float)
        n = min(len(truth), len(pred))
        error = pred[:n] - truth[:n]
        comparisons.append(ModelComparison(name, float(np.mean(error ** 2)),
                                           float(np.mean(np.abs(error)))))
    return comparisons


def write_model_comparison(comparisons: Sequence[ModelComparison], path: PathLike,
                           notes: Sequence[str] = ()) -> Path:
    """Write results/model_comparison.txt with MSE, MAE and the best model."""
    lines = [
        "Model prediction accuracy (cumulative confirmed cases, Hubei Province)",
        "=" * 60,
        f"{'model':<10}{'MSE':>18}{'MAE':>18}",
    ]
    for item in comparisons:
        lines.append(f"{item.model_name:<10}{item.mse:>18.2f}{item.mae:>18.2f}")
    if comparisons:
        best = min(comparisons, key=lambda item: item.mse)
        lines.append("")
        lines.append(f"Best model by MSE: {best.model_name}")
    if notes:
        lines.append("")
        lines.extend(notes)
    return write_text_file(path, "\n".join(lines) + "\n")


def latent_period_comparison(base_config: Dict[str, object],
                             path: PathLike) -> List[LatentPeriodComparison]:
    """Compare SEIR outcomes without and with infectiousness during incubation."""
    rows: List[LatentPeriodComparison] = []
    for flag, factor in ((False, 0.0), (True, 1.0)):
        config = dict(base_config)
        config["exposed_infectiousness"] = factor
        metrics = _seir_metrics(config)
        rows.append(LatentPeriodComparison(flag, metrics["peak_infected"],
                                           metrics["peak_day"], metrics["final_size"]))
    lines = [
        "Latent period (incubation) infectiousness comparison (SEIR model)",
        "=" * 60,
        f"{'infectious in E':<18}{'peak infected':>16}{'peak day':>12}{'final size':>16}",
    ]
    for row in rows:
        label = "yes" if row.infectious_during_incubation else "no"
        lines.append(f"{label:<18}{row.peak_infected:>16.2f}{row.peak_day:>12.0f}"
                     f"{row.final_size:>16.2f}")
    if len(rows) == 2:
        difference = rows[1].peak_infected - rows[0].peak_infected
        lines.append("")
        lines.append(f"Peak difference (infectious minus non-infectious) = {difference:.2f}")
    write_text_file(path, "\n".join(lines) + "\n")
    return rows
