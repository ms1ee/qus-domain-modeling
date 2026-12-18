"""Prediction-accuracy comparison of SI, SIR and SEIR models against observed data."""

from __future__ import annotations

import numpy as np

from file_utils import write_text
from parameter_estimation import fit_si, fit_seir, fit_sir, predict_with_fit


def evaluate_predictions(observed, predicted) -> dict:
    """Return mean squared error and mean absolute error between two arrays.

    Raises
    ------
    ValueError
        If the arrays are empty or have different shapes.
    """
    obs = np.asarray(observed, dtype=float)
    pred = np.asarray(predicted, dtype=float)
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted arrays must have the same shape")
    if obs.size == 0:
        raise ValueError("cannot evaluate empty arrays")
    diff = pred - obs
    return {"mse": float(np.mean(diff ** 2)), "mae": float(np.mean(np.abs(diff)))}


def compare_models(series: dict, population: float, test_days: int = 14, output_path=None) -> dict:
    """Fit each model on the training window, predict the whole record and compare errors.

    The last ``test_days`` observations are held out as the test window.

    Returns
    -------
    dict
        Keys "rows" (per model and variable metrics), "best_model" (lowest test MSE on I),
        "test_days", and "fits".
    """
    I = np.asarray(series["I"], dtype=float)
    R = np.asarray(series["R"], dtype=float)
    S = np.asarray(series["S"], dtype=float)
    E = np.asarray(series["E"], dtype=float)
    n = I.size
    test_days = int(test_days)
    train_end = n - test_days
    if test_days < 1 or train_end < 5:
        raise ValueError("not enough observations for the requested test window")

    fits = {
        "SI": fit_si(I[:train_end], population, S[0], I[0]),
        "SIR": fit_sir(I[:train_end], R[:train_end], population, S[0], I[0], R[0]),
        "SEIR": fit_seir(I[:train_end], R[:train_end], population, S[0], E[0], I[0], R[0]),
    }

    rows = []
    for name in ("SI", "SIR", "SEIR"):
        prediction = predict_with_fit(fits[name], days=n - 1)
        for variable in ("I", "R"):
            if variable not in prediction:
                continue
            observed = np.asarray(series[variable], dtype=float)
            predicted = prediction[variable]
            train = evaluate_predictions(observed[:train_end], predicted[:train_end])
            test = evaluate_predictions(observed[train_end:], predicted[train_end:])
            rows.append(
                {
                    "model": name,
                    "variable": variable,
                    "mse_train": train["mse"],
                    "mae_train": train["mae"],
                    "mse_test": test["mse"],
                    "mae_test": test["mae"],
                }
            )

    infectious_rows = [row for row in rows if row["variable"] == "I"]
    best = min(infectious_rows, key=lambda row: row["mse_test"])["model"]

    if output_path is not None:
        lines = [
            "Model comparison: prediction accuracy on Hubei COVID-19 data",
            f"Observation days: {n}; training window: days 0-{train_end - 1}; "
            f"test window: last {test_days} days",
            "Errors are computed on daily values of the observed compartment.",
            "",
            f"{'Model':<6}{'Var':<5}{'MSE(train)':>16}{'MAE(train)':>14}"
            f"{'MSE(test)':>16}{'MAE(test)':>14}",
        ]
        for row in rows:
            lines.append(
                f"{row['model']:<6}{row['variable']:<5}{row['mse_train']:>16.4f}"
                f"{row['mae_train']:>14.4f}{row['mse_test']:>16.4f}{row['mae_test']:>14.4f}"
            )
        lines.append("")
        lines.append("Fitted parameters (training window):")
        for name in ("SI", "SIR", "SEIR"):
            params = ", ".join(f"{k}={v:.5f}" for k, v in fits[name]["parameters"].items())
            lines.append(f"  {name}: {params}")
        lines.append("")
        lines.append(f"Best model on infectious cases I (lowest test MSE): {best}")
        write_text(output_path, "\n".join(lines))

    return {"rows": rows, "best_model": best, "test_days": test_days, "fits": fits}
