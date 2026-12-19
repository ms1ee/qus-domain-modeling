"""Sensitivity analysis, prediction-error metrics and latent-period comparison."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

from config import write_lines
from models.seir_model import SEIRModel


@dataclass
class SensitivityRecord:
    """Outcome of the SEIR model for one perturbed parameter value."""

    parameter_name: str
    parameter_value: float
    outcome_metric: float      # peak number of infectious individuals
    relative_change: float
    peak_day: int
    final_size: float          # recovered individuals at the end of the horizon


def _elasticity(low: float, high: float, mid: float, variation: float) -> float:
    """Normalised sensitivity (dY/Y)/(dP/P) using central differences."""
    if mid == 0 or variation == 0:
        return float("nan")
    return ((high - low) / (2.0 * mid)) / variation


class SensitivityAnalyzer:
    """Varies key SEIR parameters by +/- a fraction and records outcome changes."""

    def __init__(self, base_config: Optional[dict] = None,
                 parameter_variation_range: float = 0.2,
                 parameters: Sequence[str] = ("beta", "sigma", "gamma", "r")) -> None:
        if not 0.0 < parameter_variation_range < 1.0:
            raise ValueError("parameter_variation_range must lie in (0, 1)")
        self.base_config = SEIRModel.merge_config(SEIRModel.DEFAULTS, base_config)
        self.parameter_variation_range = float(parameter_variation_range)
        self.parameters = tuple(parameters)
        self.records: List[SensitivityRecord] = []

    @staticmethod
    def outcomes(config: dict):
        """(peak infectious, peak day, final recovered) for one configuration."""
        result = SEIRModel(config).run_simulation()
        infected = result["I"]
        return float(infected.max()), int(np.argmax(infected)), float(result["R"][-1])

    def run(self) -> List[SensitivityRecord]:
        """Run low, base and high variants for each parameter."""
        self.records = []
        v = self.parameter_variation_range
        for name in self.parameters:
            if name not in self.base_config:
                raise KeyError(f"parameter '{name}' not in SEIR configuration")
            base_value = float(self.base_config[name])
            for factor in (1.0 - v, 1.0, 1.0 + v):
                cfg = dict(self.base_config)
                cfg[name] = base_value * factor
                peak, peak_day, final = self.outcomes(cfg)
                self.records.append(SensitivityRecord(
                    name, base_value * factor, peak, factor - 1.0, peak_day, final))
        return self.records

    def elasticities(self) -> Dict[str, Dict[str, float]]:
        """Elasticities of peak infectious and final size for each parameter."""
        result: Dict[str, Dict[str, float]] = {}
        v = self.parameter_variation_range
        for name in self.parameters:
            rows = [r for r in self.records if r.parameter_name == name]
            if len(rows) != 3:
                continue
            low, mid, high = rows
            result[name] = {
                "peak_infected": _elasticity(low.outcome_metric, high.outcome_metric,
                                             mid.outcome_metric, v),
                "final_size": _elasticity(low.final_size, high.final_size,
                                          mid.final_size, v),
            }
        return result

    def write_csv(self, path) -> Path:
        """Write the sensitivity records to CSV."""
        rows = [{
            "parameter_name": r.parameter_name,
            "parameter_value": r.parameter_value,
            "relative_change": r.relative_change,
            "peak_infected": r.outcome_metric,
            "peak_day": r.peak_day,
            "final_size": r.final_size,
        } for r in self.records]
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(rows).to_csv(path, index=False, float_format="%.6g")
        return path

    def write_summary(self, path) -> Path:
        """Write a short text summary with elasticities and the most influential parameter."""
        elas = self.elasticities()
        lines = ["Sensitivity analysis of the SEIR model",
                 f"Parameter variation: +/-{self.parameter_variation_range * 100:.0f}%",
                 "", "Elasticities (central difference):"]
        for name, values in elas.items():
            lines.append(f"  {name}: peak_infected={values['peak_infected']:.4f}, "
                         f"final_size={values['final_size']:.4f}")
        if elas:
            most = max(elas, key=lambda k: abs(np.nan_to_num(elas[k]["final_size"])))
            lines.append(f"Most influential parameter on final size: {most}")
        return write_lines(Path(path), lines)


@dataclass
class PredictionError:
    """Mean squared and mean absolute error of one model."""

    model_name: str
    mse: float
    mae: float


class ModelEvaluator:
    """Computes prediction errors (MSE, MAE) and ranks models."""

    comparison_criteria = ("MSE", "MAE")

    def __init__(self) -> None:
        self.errors: List[PredictionError] = []

    def evaluate(self, observed: np.ndarray,
                 predictions: Dict[str, np.ndarray]) -> List[PredictionError]:
        """Compare each prediction array with observations (same shape)."""
        obs = np.asarray(observed, dtype=float)
        self.errors = []
        for name, pred in predictions.items():
            p = np.asarray(pred, dtype=float)
            if p.shape != obs.shape:
                raise ValueError(f"prediction for '{name}' has shape {p.shape}, "
                                 f"expected {obs.shape}")
            diff = p - obs
            mask = np.isfinite(diff)
            if not mask.any():
                raise ValueError(f"no finite values to evaluate for '{name}'")
            self.errors.append(PredictionError(
                name,
                float(np.mean(diff[mask] ** 2)),
                float(np.mean(np.abs(diff[mask])))))
        return self.errors

    def best_model(self) -> Optional[PredictionError]:
        """Model with the smallest MSE."""
        return min(self.errors, key=lambda e: e.mse) if self.errors else None

    def write_report(self, path, n_points: int, notes: Sequence[str] = ()) -> Path:
        """Write the model comparison file."""
        lines = ["Model prediction error comparison", "=" * 40,
                 f"Observed points per series: {n_points} (columns: infectious I, recovered R)"]
        for err in self.errors:
            lines.append(f"{err.model_name}: MSE={err.mse:.4g}, MAE={err.mae:.4g}")
        best = self.best_model()
        if best:
            lines.append(f"Best model by MSE: {best.model_name}")
        lines.extend(notes)
        return write_lines(Path(path), lines)


class LatentPeriodComparison:
    """Compares SEIR outcomes with and without infectiousness in the latent period."""

    def __init__(self, base_config: Optional[dict] = None) -> None:
        self.base_config = SEIRModel.merge_config(SEIRModel.DEFAULTS, base_config)
        self.results: Dict[str, Dict[str, float]] = {}
        self.comparison_summary = ""

    def run(self) -> Dict[str, Dict[str, float]]:
        """Run both variants and summarise peak, final size and total infections."""
        for label, flag in (("without_latent_infectiousness", False),
                            ("with_latent_infectiousness", True)):
            cfg = dict(self.base_config, infectious_in_latent=flag)
            model = SEIRModel(cfg)
            res = model.run_simulation()
            infected = res["I"]
            self.results[label] = {
                "peak_infected": float(infected.max()),
                "peak_day": float(np.argmax(infected)),
                "final_recovered": float(res["R"][-1]),
                "total_ever_infected": float(model.N - res["S"][-1]),
                "R0_basic": float(res["R0_basic"]),
            }
        without = self.results["without_latent_infectiousness"]
        with_latent = self.results["with_latent_infectiousness"]
        delta_peak = with_latent["peak_infected"] - without["peak_infected"]
        delta_total = with_latent["total_ever_infected"] - without["total_ever_infected"]
        direction = "higher" if delta_peak > 0 else "lower or equal"
        self.comparison_summary = (
            f"Allowing latent-period infectiousness changes the peak infectious count by "
            f"{delta_peak:+.1f} ({direction} peak) and the total ever infected by "
            f"{delta_total:+.1f}.")
        return self.results

    def write(self, path) -> Path:
        """Write the comparison file."""
        lines = ["Latent period infectiousness comparison (SEIR)", "=" * 50]
        for label, metrics in self.results.items():
            lines.append(label)
            for key, value in metrics.items():
                lines.append(f"  {key}: {value:.4f}")
        lines.append("")
        lines.append(self.comparison_summary)
        return write_lines(Path(path), lines)
