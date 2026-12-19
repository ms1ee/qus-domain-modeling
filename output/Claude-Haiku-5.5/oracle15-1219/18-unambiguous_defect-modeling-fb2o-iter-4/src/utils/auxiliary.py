"""Auxiliary helpers: formatted output and rank computation."""

import numpy as np


DECIMAL_PRECISION = 4
_RANK_TOLERANCE_FACTOR = 1e-10


def _format_value(value):
    value = float(value)
    if abs(value) < 0.5 * 10 ** (-DECIMAL_PRECISION):
        value = 0.0
    return f"{value:.{DECIMAL_PRECISION}f}"


def print_array(A):
    """Print only the values of A to stdout, one row per line."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    width = max(len(_format_value(v)) for v in A.ravel()) if A.size else 0
    for row in A:
        print("  ".join(_format_value(v).rjust(width) for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    if A.size == 0:
        return 0
    return int(np.linalg.matrix_rank(A, tol=_RANK_TOLERANCE_FACTOR * max(A.shape) * max(1.0, float(np.max(np.abs(A))))))
