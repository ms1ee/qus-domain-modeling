"""Auxiliary helpers: formatted output and matrix rank."""

import math

import numpy as np

DEFAULT_PRECISION = 4


def _format_value(value, precision):
    value = float(value)
    if not math.isfinite(value):
        return str(value)
    if abs(value) < 0.5 * 10 ** (-precision):
        value = 0.0
    return f"{value:.{precision}f}"


def print_array(A, precision=DEFAULT_PRECISION):
    """Print only the values of A to stdout, one row per line."""
    arr = np.asarray(A, dtype=float)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    if arr.ndim != 2:
        raise ValueError("print_array expects a 1-D or 2-D array.")
    cells = [[_format_value(v, precision) for v in row] for row in arr]
    width = max((len(c) for row in cells for c in row), default=1)
    for row in cells:
        print("  ".join(c.rjust(width) for c in row))


def rank_of_matrix(A):
    """Return the numerical rank of A as an int."""
    arr = np.asarray(A, dtype=float)
    if arr.size == 0:
        return 0
    return int(np.linalg.matrix_rank(arr))
