"""Auxiliary helpers: matrix printing and rank computation."""

import numpy as np

DECIMAL_PRECISION = 4


def _format_value(v):
    """Format a single value with consistent decimal precision."""
    x = float(v)
    if x == 0.0:
        x = 0.0  # normalize negative zero
    return f"{x:.{DECIMAL_PRECISION}f}"


def print_array(A):
    """Print only the values of matrix A to stdout, one row per line.

    Values are formatted with a consistent number of decimal places
    (DECIMAL_PRECISION) and separated by single spaces.
    """
    M = np.asarray(A, dtype=float)
    if M.ndim == 1:
        M = M.reshape(1, -1)
    for row in M:
        print(" ".join(_format_value(v) for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    M = np.asarray(A, dtype=float)
    if M.size == 0:
        return 0
    return int(np.linalg.matrix_rank(M))
