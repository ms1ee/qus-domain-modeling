"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np


DECIMAL_PRECISION = 6


def _format_value(value: float, precision: int = DECIMAL_PRECISION) -> str:
    text = f"{value:.{precision}f}"
    # Avoid printing negative zero such as "-0.000000"
    if float(text) == 0.0:
        text = f"{0.0:.{precision}f}"
    return text


def print_array(A):
    """Print only the values of A to stdout with consistent decimal precision."""
    arr = np.asarray(A, dtype=float)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    for row in arr:
        print("  ".join(_format_value(float(v)) for v in row))


def rank_of_matrix(A) -> int:
    """Return the numerical rank of A."""
    arr = np.asarray(A, dtype=float)
    if arr.size == 0:
        return 0
    return int(np.linalg.matrix_rank(arr))
