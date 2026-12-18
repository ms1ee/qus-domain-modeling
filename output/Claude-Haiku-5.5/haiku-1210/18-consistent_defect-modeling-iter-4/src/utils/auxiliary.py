"""Auxiliary computations: formatted printing and rank calculation."""

import numpy as np

DECIMAL_PRECISION = 4


def _format_value(v):
    if abs(v) < 0.5 * 10 ** (-DECIMAL_PRECISION):
        v = 0.0
    return "%.*f" % (DECIMAL_PRECISION, v)


def print_array(A):
    """Print only the values of A to stdout with consistent decimal precision."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    for row in A:
        print("  ".join(_format_value(float(v)) for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of A as an integer."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    if A.size == 0:
        return 0
    return int(np.linalg.matrix_rank(A))
