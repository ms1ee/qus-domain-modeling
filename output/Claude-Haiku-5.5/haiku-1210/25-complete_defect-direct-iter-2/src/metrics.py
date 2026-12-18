"""Prediction error metrics: MSE, MAE, RMSE and the coefficient of determination."""

import math

import numpy as np


def _as_pair(observed, predicted):
    """Convert inputs to flat float arrays and check that their shapes agree."""
    obs = np.asarray(observed, dtype=float).ravel()
    pred = np.asarray(predicted, dtype=float).ravel()
    if obs.shape != pred.shape:
        raise ValueError("observed and predicted arrays must have the same length")
    return obs, pred


def mse(observed, predicted):
    """Mean squared error (NaN for empty input)."""
    obs, pred = _as_pair(observed, predicted)
    if obs.size == 0:
        return math.nan
    return float(np.mean((obs - pred) ** 2))


def mae(observed, predicted):
    """Mean absolute error (NaN for empty input)."""
    obs, pred = _as_pair(observed, predicted)
    if obs.size == 0:
        return math.nan
    return float(np.mean(np.abs(obs - pred)))


def rmse(observed, predicted):
    """Root mean squared error."""
    return math.sqrt(mse(observed, predicted)) if np.size(observed) else math.nan


def r_squared(observed, predicted):
    """Coefficient of determination; NaN when the observations are constant."""
    obs, pred = _as_pair(observed, predicted)
    if obs.size == 0:
        return math.nan
    ss_tot = float(np.sum((obs - np.mean(obs)) ** 2))
    if ss_tot <= 0.0:
        return math.nan
    ss_res = float(np.sum((obs - pred) ** 2))
    return 1.0 - ss_res / ss_tot


def evaluate_prediction(observed, predicted):
    """Return a dictionary with MSE, MAE, RMSE and R2."""
    error_mse = mse(observed, predicted)
    return {
        "MSE": error_mse,
        "MAE": mae(observed, predicted),
        "RMSE": math.sqrt(error_mse) if not math.isnan(error_mse) else math.nan,
        "R2": r_squared(observed, predicted),
    }
