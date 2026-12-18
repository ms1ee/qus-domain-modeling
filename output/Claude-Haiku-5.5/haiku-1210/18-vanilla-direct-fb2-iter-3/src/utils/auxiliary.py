"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np


PRECISION = 4


def _clean(value, precision=PRECISION):
    """Map values that would print as zero (including -0.0) to 0.0."""
    if abs(value) < 0.5 * 10 ** (-precision):
        return 0.0
    return float(value)


def print_array(A):
    """Print only the values of matrix A, one row per line, with consistent precision."""
    arr = np.asarray(A, dtype=float)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    width = PRECISION + 6
    for row in arr:
        print(" ".join(f"{_clean(x):{width}.{PRECISION}f}" for x in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A."""
    arr = np.asarray(A, dtype=float)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    return int(np.linalg.matrix_rank(arr))
