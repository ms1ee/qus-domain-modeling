"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np


DECIMAL_PRECISION = 4
_ZERO_THRESHOLD = 0.5 * 10 ** (-DECIMAL_PRECISION)


def _format_value(v):
    v = float(v)
    if abs(v) < _ZERO_THRESHOLD:
        v = 0.0
    return "{:.{p}f}".format(v, p=DECIMAL_PRECISION)


def print_array(A):
    """Print only the values of A to stdout, one row per line."""
    A = np.asarray(A, dtype=float)
    if A.ndim == 1:
        A = A.reshape(1, -1)
    if A.size == 0:
        print("(empty)")
        return
    width = max(len(_format_value(v)) for v in A.ravel())
    for row in A:
        print("  ".join(_format_value(v).rjust(width) for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of A as an int."""
    A = np.asarray(A, dtype=float)
    if A.size == 0:
        return 0
    if A.ndim == 1:
        A = A.reshape(1, -1)
    return int(np.linalg.matrix_rank(A))
