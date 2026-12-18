"""Auxiliary matrix utilities: output formatting and rank computation."""

import numpy as np


DECIMAL_PRECISION = 6


def _format_value(x):
    """Format one value with consistent decimal precision (no negative zero)."""
    value = float(x)
    if value == 0.0:
        value = 0.0  # normalize -0.0 to 0.0
    return f"{value:.{DECIMAL_PRECISION}f}"


def print_array(A):
    """Print the values of matrix A to stdout, one row per line.

    Every value is printed with the same number of decimal places
    (DECIMAL_PRECISION), so the output format is consistent.
    """
    A = np.asarray(A, dtype=float)
    if A.ndim == 1:
        A = A.reshape(1, -1)
    for row in A:
        print("  ".join(_format_value(x) for x in row))


def rank_of_matrix(A) -> int:
    """Return the numerical rank of matrix A."""
    A = np.asarray(A, dtype=float)
    if A.size == 0:
        return 0
    return int(np.linalg.matrix_rank(A))
