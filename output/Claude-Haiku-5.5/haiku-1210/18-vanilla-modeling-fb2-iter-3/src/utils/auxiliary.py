"""Auxiliary computations: formatted output and rank calculation."""

import numpy as np

DECIMAL_PRECISION = 4


def _format_value(value):
    text = f"{value:.{DECIMAL_PRECISION}f}"
    if text.startswith("-") and float(text) == 0.0:
        text = text[1:]
    return text


def print_array(A):
    """Print only the values of A, one row per line, with fixed decimal precision."""
    arr = np.atleast_2d(np.asarray(A, dtype=float))
    for row in arr:
        print(" ".join(_format_value(float(v)) for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A."""
    arr = np.asarray(A, dtype=float)
    if arr.size == 0:
        return 0
    return int(np.linalg.matrix_rank(arr))
