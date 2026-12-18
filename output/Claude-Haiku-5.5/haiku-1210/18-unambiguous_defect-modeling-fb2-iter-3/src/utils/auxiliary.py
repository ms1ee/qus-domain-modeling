"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np

DECIMAL_PRECISION = 4
RANK_TOLERANCE = None  # None lets numpy choose a default tolerance


def print_array(A):
    """Print only the values of matrix A to stdout, with fixed precision."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    width = DECIMAL_PRECISION + 6
    for row in A:
        print("  ".join(f"{v:{width}.{DECIMAL_PRECISION}f}" for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    if A.size == 0:
        return 0
    return int(np.linalg.matrix_rank(A, tol=RANK_TOLERANCE))
