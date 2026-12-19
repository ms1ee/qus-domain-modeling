"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np

DECIMAL_PRECISION = 4


def _format_value(value, precision=DECIMAL_PRECISION):
    value = float(value)
    if abs(value) < 0.5 * 10 ** (-precision):
        value = 0.0
    return "%.*f" % (precision, value)


def print_array(A):
    """Print only the values of A to stdout, one row per line."""
    arr = np.asarray(A, dtype=float)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    for row in arr:
        print("  ".join(_format_value(v) for v in row))


def rank_of_matrix(A) -> int:
    """Return the numerical rank of matrix A."""
    arr = np.asarray(A, dtype=float)
    if arr.size == 0:
        return 0
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    return int(np.linalg.matrix_rank(arr))
