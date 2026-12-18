"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np

_PRECISION = 4


def _clean(value):
    """Avoid printing negative zero for tiny values."""
    if abs(value) < 0.5 * 10 ** (-_PRECISION):
        return 0.0
    return float(value)


def print_array(A):
    """Print only the values of matrix A to stdout, formatted to 4 decimals."""
    arr = np.atleast_2d(np.asarray(A, dtype=float))
    for row in arr:
        print("  ".join(f"{_clean(v):>10.{_PRECISION}f}" for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    arr = np.atleast_2d(np.asarray(A, dtype=float))
    if arr.size == 0:
        return 0
    return int(np.linalg.matrix_rank(arr))
