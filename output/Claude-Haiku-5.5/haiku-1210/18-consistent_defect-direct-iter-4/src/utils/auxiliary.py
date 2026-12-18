"""Auxiliary computations and output formatting for matrices."""

import numpy as np


def _format_value(x):
    # Full floating-point precision using the shortest round-trip representation.
    return repr(float(x))


def print_array(A):
    """Print only the values of A to stdout, one row per line, space-separated."""
    A = np.asarray(A, dtype=float)
    if A.ndim == 1:
        A = A.reshape(1, -1)
    for row in A:
        print(" ".join(_format_value(x) for x in row))


def rank_of_matrix(A):
    """Return the numerical rank of A as an int."""
    A = np.asarray(A, dtype=float)
    return int(np.linalg.matrix_rank(A))
