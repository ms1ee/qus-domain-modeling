"""Prediction error metrics (MSE, MAE) and model comparison output."""

from dataclasses import dataclass

import numpy as np

from report import write_text_file


@dataclass
class PredictionError:
    """Prediction error metrics of one model."""

    model_name: str
    mse: float
    mae: float


class ModelEvaluator:
    """Computes prediction errors of several models against observations."""

    SUPPORTED_METRICS = ("MSE", "MAE")

    def __init__(self, metrics_used=None):
        metrics = list(metrics_used or self.SUPPORTED_METRICS)
        unknown = [m for m in metrics if m not in self.SUPPORTED_METRICS]
        if unknown:
            raise ValueError(f"unsupported metrics: {unknown}")
        self.metrics_used = metrics

    def compute_error(self, model_name, observed, predicted):
        """MSE and MAE between observed and predicted series (NaN pairs are skipped)."""
        obs = np.asarray(observed, dtype=float)
        pred = np.asarray(predicted, dtype=float)
        n = min(len(obs), len(pred))
        if n == 0:
            raise ValueError("cannot evaluate empty series")
        obs = obs[:n]
        pred = pred[:n]
        mask = np.isfinite(obs) & np.isfinite(pred)
        if not mask.any():
            raise ValueError(f"no finite pairs to evaluate for {model_name}")
        diff = pred[mask] - obs[mask]
        return PredictionError(model_name, float(np.mean(diff ** 2)), float(np.mean(np.abs(diff))))

    def compare(self, observed, predictions):
        """Evaluate every model in ``predictions`` (dict name -> series)."""
        errors = []
        for name, predicted in predictions.items():
            try:
                errors.append(self.compute_error(name, observed, predicted))
            except ValueError as exc:
                errors.append(PredictionError(name, float("nan"), float("nan")))
                print(f"Warning: could not evaluate {name}: {exc}")
        return errors

    @staticmethod
    def best_model(errors):
        """Return the model with the smallest finite MSE, or None."""
        finite = [e for e in errors if np.isfinite(e.mse)]
        if not finite:
            return None
        return min(finite, key=lambda e: e.mse)


def write_model_comparison(path, errors, estimates=None):
    """Write the MSE/MAE table and the best-model conclusion to a text file."""
    lines = ["Model prediction comparison (observed active cases I)", ""]
    lines.append(f"{'model':<10}{'MSE':>22}{'MAE':>22}")
    for item in errors:
        lines.append(f"{item.model_name:<10}{item.mse:>22.6g}{item.mae:>22.6g}")
    best = ModelEvaluator.best_model(errors)
    lines.append("")
    if best is not None:
        lines.append(f"Best model by MSE: {best.model_name}")
    else:
        lines.append("No model could be evaluated.")
    if estimates:
        lines.append("")
        lines.append("Fitted parameters used for prediction:")
        for name, results in estimates.items():
            for item in results or []:
                lines.append(f"  {name}: {item.parameter_name} = {item.fitted_value:.6g}")
    write_text_file(path, "\n".join(lines) + "\n")
    return path
