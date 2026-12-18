"""Seasonal-trend decomposition (STL-style) implemented with numpy and pandas.

The decomposition follows the STL structure: an inner loop that estimates the
seasonal cycle-subseries (per-position means) and a trend smoother, plus outer
robustness iterations that down-weight outliers with bisquare weights. The trend
smoother is a centered moving average, which keeps the implementation dependency-free.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def _moving_average(values: np.ndarray, window: int) -> np.ndarray:
    series = pd.Series(values, dtype=float)
    return series.rolling(window=window, center=True, min_periods=1).mean().to_numpy()


def _weighted_cycle_means(
    values: np.ndarray, weights: np.ndarray, positions: np.ndarray, period: int
) -> np.ndarray:
    numerator = np.bincount(positions, weights=values * weights, minlength=period)
    denominator = np.bincount(positions, weights=weights, minlength=period)
    return numerator / np.where(denominator > 0, denominator, 1.0)


def _bisquare_weights(residual: np.ndarray) -> np.ndarray:
    scale = 6.0 * float(np.median(np.abs(residual)))
    if scale <= 1e-12:
        return np.ones_like(residual)
    u = residual / scale
    weights = np.where(np.abs(u) < 1.0, (1.0 - u ** 2) ** 2, 0.0)
    if weights.sum() <= 0:
        return np.ones_like(residual)
    return weights


def stl_decompose(
    series: "pd.Series | np.ndarray | list[float]",
    period: int = 7,
    iterations: int = 2,
    robust: bool = True,
) -> dict:
    """Decompose a series into trend, seasonal and residual components.

    Returns a dict with keys ``trend``, ``seasonal``, ``residual`` (numpy arrays of the
    input length), ``seasonal_profile`` (centered seasonal values for each position in
    the period) and ``period``.
    """
    y = np.asarray(series, dtype=float)
    if y.ndim != 1:
        raise ValueError("stl_decompose expects a one-dimensional series")
    if period < 2:
        raise ValueError("period must be at least 2")
    if iterations < 1:
        raise ValueError("iterations must be at least 1")
    if y.size < 2 * period:
        raise ValueError("series must contain at least two full seasonal periods")

    positions = np.arange(y.size) % period
    weights = np.ones(y.size)
    trend = _moving_average(y, period)
    cycle = np.zeros(period)
    seasonal = np.zeros(y.size)

    for _ in range(iterations):
        cycle = _weighted_cycle_means(y - trend, weights, positions, period)
        cycle = cycle - cycle.mean()
        seasonal = cycle[positions]
        trend = _moving_average(y - seasonal, period)
        residual = y - trend - seasonal
        if robust:
            weights = _bisquare_weights(residual)

    residual = y - trend - seasonal
    return {
        "trend": trend,
        "seasonal": seasonal,
        "residual": residual,
        "seasonal_profile": cycle,
        "period": period,
    }
