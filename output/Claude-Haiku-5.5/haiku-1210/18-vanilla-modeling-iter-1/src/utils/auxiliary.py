"""Auxiliary helpers: formatted output and rank computation."""

import numpy as np

DECIMAL_PRECISION = 4


def _format_value(x, precision=DECIMAL_PRECISION):
    value = float(x)
    if abs(value) < 0.5 * 10 ** (-precision):
        value = 0.0  # avoid printing negative zero
    return f"{value:.{precision}f}"


def print_array(A):
    """Print only the values of matrix A to stdout with fixed decimal precision."""
    arr = np.atleast_2d(np.asarray(A, dtype=float))
    for row in arr:
        print(" ".join(_format_value(x) for x in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    arr = np.asarray(A, dtype=float)
    if arr.size == 0:
        return 0
    return int(np.linalg.matrix_rank(arr))
