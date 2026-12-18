"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np


DECIMAL_PRECISION = 4
RANK_TOLERANCE = None  # None lets numpy choose its default tolerance


def print_array(A):
    """Print only the values of A to stdout, one row per line."""
    A = np.asarray(A, dtype=float)
    if A.ndim == 1:
        A = A.reshape(1, -1)
    for row in A:
        print(" ".join(f"{value:12.{DECIMAL_PRECISION}f}" for value in row))


def rank_of_matrix(A):
    """Return the numerical rank of A as an int."""
    A = np.asarray(A, dtype=float)
    if A.size == 0:
        return 0
    if RANK_TOLERANCE is None:
        return int(np.linalg.matrix_rank(A))
    return int(np.linalg.matrix_rank(A, tol=RANK_TOLERANCE))
