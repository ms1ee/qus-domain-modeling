"""Prediction-accuracy metrics (MSE, MAE) and comparison of the fitted models."""

import numpy as np

import report


def _checked_arrays(y_true, y_pred):
    """Convert inputs to float arrays and validate shape and finiteness."""
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    if y_true.shape != y_pred.shape:
        raise ValueError("y_true and y_pred must have the same shape")
    if y_true.size == 0:
        raise ValueError("Cannot compute error metrics on empty arrays")
    if not (np.all(np.isfinite(y_true)) and np.all(np.isfinite(y_pred))):
        raise ValueError("Error metrics require finite values")
    return y_true, y_pred


def mean_squared_error(y_true, y_pred):
    """Mean squared error between observations and predictions."""
    y_true, y_pred = _checked_arrays(y_true, y_pred)
    return float(np.mean((y_true - y_pred) ** 2))


def mean_absolute_error(y_true, y_pred):
    """Mean absolute error between observations and predictions."""
    y_true, y_pred = _checked_arrays(y_true, y_pred)
    return float(np.mean(np.abs(y_true - y_pred)))


def evaluate_result(result):
    """Compute fit-window and test-window MSE/MAE for one fitted model.

    Returns:
        list of dicts, one per fitted variable.
    """
    n_train = result["n_train"]
    rows = []
    for var in result["variables"]:
        obs = result["observed"][var]
        pred = result["predictions"][var]
        row = {
            "model": result["model"],
            "variable": var,
            "fit_mse": mean_squared_error(obs[:n_train], pred[:n_train]),
            "fit_mae": mean_absolute_error(obs[:n_train], pred[:n_train]),
        }
        if obs[n_train:].size:
            row["test_mse"] = mean_squared_error(obs[n_train:], pred[n_train:])
            row["test_mae"] = mean_absolute_error(obs[n_train:], pred[n_train:])
        else:
            row["test_mse"] = float("nan")
            row["test_mae"] = float("nan")
        rows.append(row)
    return rows


def compare_models(results):
    """Compare fitted models by prediction accuracy.

    The score of a model is the mean over its variables of the test-window
    MSE (or the fit-window MSE if there is no test window). Lower is better.

    Returns:
        dict with keys "rows", "failed", "scores" and "best_model".
    """
    rows, failed, scores = [], [], {}
    for res in results:
        if res["predictions"] is None:
            failed.append(res["model"])
            continue
        model_rows = evaluate_result(res)
        rows.extend(model_rows)
        test_values = [r["test_mse"] for r in model_rows if not np.isnan(r["test_mse"])]
        if test_values:
            scores[res["model"]] = float(np.mean(test_values))
        else:
            scores[res["model"]] = float(np.mean([r["fit_mse"] for r in model_rows]))
    best = min(scores, key=scores.get) if scores else None
    return {"rows": rows, "failed": failed, "scores": scores, "best_model": best}


def format_comparison(comparison):
    """Return the lines of the model comparison report."""
    lines = ["Model prediction accuracy comparison",
             "Fit window = training days; test window = remaining days (out-of-sample).",
             ""]
    header = (f"{'model':<8}{'variable':<10}{'fit_MSE':>16}{'fit_MAE':>14}"
              f"{'test_MSE':>16}{'test_MAE':>14}")
    lines.append(header)
    for row in comparison["rows"]:
        lines.append(f"{row['model']:<8}{row['variable']:<10}{row['fit_mse']:>16.4f}"
                     f"{row['fit_mae']:>14.4f}{row['test_mse']:>16.4f}{row['test_mae']:>14.4f}")
    lines.append("")
    for name, score in comparison["scores"].items():
        lines.append(f"Score (mean test MSE) {name}: {score:.4f}")
    if comparison["failed"]:
        lines.append(f"Models without estimates: {', '.join(comparison['failed'])}")
    if comparison["best_model"]:
        lines.append(f"Conclusion: {comparison['best_model']} gives the most accurate "
                     "out-of-sample predictions among the fitted models.")
    else:
        lines.append("Conclusion: no model could be evaluated.")
    return lines


def save_comparison(comparison, path):
    """Write the model comparison to ``path`` (directories must exist)."""
    report.write_lines(format_comparison(comparison), path)
