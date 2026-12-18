"""Model evaluation: prediction error metrics, sensitivity analysis and the
latent-period (infectiousness during incubation) comparison."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, List, Mapping, Sequence, Tuple, Union

import numpy as np
import pandas as pd

from models.seir_model import SEIRModel

logger = logging.getLogger(__name__)


class ModelEvaluator:
    """Compute MSE and MAE between model predictions and observations."""

    def __init__(self) -> None:
        self.mse: float = float("nan")
        self.mae: float = float("nan")

    @staticmethod
    def _check(predicted: Sequence[float], observed: Sequence[float]) -> Tuple[np.ndarray, np.ndarray]:
        p = np.asarray(predicted, dtype=float).ravel()
        o = np.asarray(observed, dtype=float).ravel()
        if p.size == 0 or p.shape != o.shape:
            raise ValueError("predicted and observed series must be non-empty and equally long")
        if not (np.all(np.isfinite(p)) and np.all(np.isfinite(o))):
            raise ValueError("series contain non-finite values")
        return p, o

    @classmethod
    def mean_squared_error(cls, predicted: Sequence[float], observed: Sequence[float]) -> float:
        p, o = cls._check(predicted, observed)
        return float(np.mean((p - o) ** 2))

    @classmethod
    def mean_absolute_error(cls, predicted: Sequence[float], observed: Sequence[float]) -> float:
        p, o = cls._check(predicted, observed)
        return float(np.mean(np.abs(p - o)))

    def evaluate(self, predicted: Sequence[float], observed: Sequence[float]) -> Dict[str, float]:
        """Store and return MSE, MAE and RMSE."""
        self.mse = self.mean_squared_error(predicted, observed)
        self.mae = self.mean_absolute_error(predicted, observed)
        return {"mse": self.mse, "mae": self.mae, "rmse": float(np.sqrt(self.mse))}


def compare_models(
    observed: Mapping[str, Sequence[float]],
    predictions: Mapping[str, Mapping[str, Sequence[float]]],
) -> List[dict]:
    """Compare prediction accuracy of several models on I and R."""
    evaluator = ModelEvaluator()
    rows: List[dict] = []
    for name, pred in predictions.items():
        row: Dict[str, object] = {"model": name}
        mses: List[float] = []
        maes: List[float] = []
        for var in ("I", "R"):
            metrics = evaluator.evaluate(pred[var], observed[var])
            row[f"{var}_mse"] = metrics["mse"]
            row[f"{var}_mae"] = metrics["mae"]
            mses.append(metrics["mse"])
            maes.append(metrics["mae"])
        row["mean_mse"] = float(np.mean(mses))
        row["mean_mae"] = float(np.mean(maes))
        rows.append(row)
    return rows


def write_model_comparison(rows: Sequence[dict], path: Union[str, Path], notes: Sequence[str] = ()) -> Path:
    """Write the comparison table and the best-model conclusion."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "Model comparison (prediction accuracy against Hubei data)",
        "=" * 70,
        "MSE and MAE are computed for active infectious cases I(t) and removed cases R(t).",
        "",
        f"{'model':<24}{'I_MSE':>16}{'I_MAE':>14}{'R_MSE':>16}{'R_MAE':>14}{'mean_MSE':>16}",
    ]
    for row in rows:
        lines.append(
            f"{row['model']:<24}{row['I_mse']:>16.4g}{row['I_mae']:>14.4g}"
            f"{row['R_mse']:>16.4g}{row['R_mae']:>14.4g}{row['mean_mse']:>16.4g}"
        )
    if rows:
        best = min(rows, key=lambda r: r["mean_mse"])
        lines.append("")
        lines.append(f"Conclusion: best predictive accuracy (lowest mean MSE) -> {best['model']}")
    lines.extend(notes)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def compare_latent_infectiousness(seir_config: Mapping[str, object]) -> List[dict]:
    """Compare SEIR outcomes with and without infectiousness in the latent period."""
    rows: List[dict] = []
    for flag in (False, True):
        cfg = dict(seir_config)
        cfg["latent_infectiousness"] = flag
        model = SEIRModel(cfg)
        res = model.run_simulation()
        infected = res["I"]
        peak_day = int(np.argmax(infected))
        epidemic_size = model.N - res["S"][-1]
        rows.append(
            {
                "latent_infectiousness": flag,
                "peak_infected": float(infected[peak_day]),
                "peak_day": peak_day,
                "final_recovered": float(res["R"][-1]),
                "final_epidemic_size": float(epidemic_size),
                "epidemic_size_fraction": float(epidemic_size / model.N),
                "R0_basic": float(res["R0_basic"]),
            }
        )
    logger.info("latent-period comparison computed for %d configurations", len(rows))
    return rows


def write_latent_comparison(rows: Sequence[dict], path: Union[str, Path]) -> Path:
    """Write the latent-period comparison to a text file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "Latent-period infectiousness comparison (SEIR model)",
        "=" * 70,
        "latent_infectiousness=True means exposed individuals also transmit (factor latent_infectivity).",
        "",
    ]
    for row in rows:
        lines.append(f"Latent infectiousness: {row['latent_infectiousness']}")
        lines.append(f"  R0 (beta/gamma): {row['R0_basic']:.4f}")
        lines.append(f"  peak infected: {row['peak_infected']:.2f} on day {row['peak_day']}")
        lines.append(f"  final recovered: {row['final_recovered']:.2f}")
        lines.append(f"  final epidemic size: {row['final_epidemic_size']:.2f} "
                     f"({100 * row['epidemic_size_fraction']:.2f}% of population)")
        lines.append("")
    if len(rows) == 2:
        delta = rows[1]["peak_infected"] - rows[0]["peak_infected"]
        lines.append(f"Change in peak infected when latent individuals transmit: {delta:+.2f}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _sensitivity_index(base: float, value: float, variation: float) -> float:
    """Relative sensitivity: (dOutput/Output) / (dParameter/Parameter)."""
    if variation == 0 or abs(base) < 1e-12:
        return float("nan")
    return float(((value - base) / base) / variation)


class SensitivityAnalysis:
    """One-at-a-time sensitivity analysis of the SEIR model."""

    PARAMETERS: Tuple[str, ...] = ("beta", "sigma", "gamma")
    COLUMNS = (
        "parameter",
        "variation",
        "value",
        "peak_infected",
        "peak_day",
        "final_recovered",
        "sensitivity_peak_infected",
        "sensitivity_final_recovered",
    )

    def __init__(
        self,
        base_config: Mapping[str, object],
        variations: Sequence[float] = (-0.2, -0.1, 0.1, 0.2),
        parameters: Sequence[str] = PARAMETERS,
    ) -> None:
        if not variations:
            raise ValueError("at least one variation is required")
        self.variations = tuple(float(v) for v in variations)
        if any(v <= -1.0 or v == 0.0 for v in self.variations):
            raise ValueError("variations must be non-zero and greater than -1")
        self.base_config = dict(base_config)
        for name in parameters:
            if name not in self.base_config or self.base_config[name] is None:
                raise ValueError(f"parameter '{name}' missing from base configuration")
        self.parameters = tuple(parameters)

    @staticmethod
    def _metrics(config: Mapping[str, object]) -> Dict[str, float]:
        res = SEIRModel(dict(config)).run_simulation()
        infected = res["I"]
        return {
            "peak_infected": float(np.max(infected)),
            "peak_day": float(np.argmax(infected)),
            "final_recovered": float(res["R"][-1]),
        }

    def run(self) -> pd.DataFrame:
        """Vary each parameter and record the outputs."""
        base = self._metrics(self.base_config)
        rows = []
        for name in self.parameters:
            base_value = float(self.base_config[name])
            for variation in self.variations:
                cfg = dict(self.base_config)
                cfg[name] = base_value * (1.0 + variation)
                metrics = self._metrics(cfg)
                rows.append(
                    {
                        "parameter": name,
                        "variation": variation,
                        "value": cfg[name],
                        "peak_infected": metrics["peak_infected"],
                        "peak_day": metrics["peak_day"],
                        "final_recovered": metrics["final_recovered"],
                        "sensitivity_peak_infected": _sensitivity_index(
                            base["peak_infected"], metrics["peak_infected"], variation
                        ),
                        "sensitivity_final_recovered": _sensitivity_index(
                            base["final_recovered"], metrics["final_recovered"], variation
                        ),
                    }
                )
        logger.info("sensitivity analysis completed (%d runs)", len(rows))
        return pd.DataFrame(rows, columns=list(self.COLUMNS))

    @staticmethod
    def summarise(table: pd.DataFrame) -> List[str]:
        """Rank parameters by mean absolute sensitivity index."""
        lines = ["Sensitivity ranking (mean |sensitivity index| over variations)"]
        scores = {}
        for name, group in table.groupby("parameter", sort=False):
            peak = group["sensitivity_peak_infected"].abs().mean()
            final = group["sensitivity_final_recovered"].abs().mean()
            scores[name] = (float(peak), float(final))
        for rank, (name, (peak, final)) in enumerate(
            sorted(scores.items(), key=lambda kv: -np.nan_to_num(kv[1][0])), start=1
        ):
            lines.append(f"  {rank}. {name}: peak-infected index={peak:.4f}, final-recovered index={final:.4f}")
        if scores:
            most = max(scores.items(), key=lambda kv: np.nan_to_num(kv[1][0]))[0]
            lines.append(f"Most influential parameter on the epidemic peak: {most}")
        return lines

    @staticmethod
    def save(table: pd.DataFrame, csv_path: Union[str, Path], summary_path: Union[str, Path]) -> Tuple[Path, Path]:
        """Write the CSV table and the textual summary."""
        csv_path = Path(csv_path)
        summary_path = Path(summary_path)
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        table.to_csv(csv_path, index=False, float_format="%.6g")
        summary_path.write_text(
            "Sensitivity analysis summary (SEIR model)\n"
            + "=" * 60
            + "\n"
            + "\n".join(SensitivityAnalysis.summarise(table))
            + "\n",
            encoding="utf-8",
        )
        return csv_path, summary_path
