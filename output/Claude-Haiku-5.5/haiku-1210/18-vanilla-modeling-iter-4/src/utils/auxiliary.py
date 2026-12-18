"""Auxiliary computations: formatted matrix output and rank calculation."""

import numpy as np

DECIMAL_PRECISION = 4
RANK_TOLERANCE = 1e-10


def print_array(A):
    """Print only the values of matrix A to stdout with consistent decimal precision."""
    arr = np.atleast_2d(np.asarray(A, dtype=float))
    width = DECIMAL_PRECISION + 6
    for row in arr:
        print("  ".join(f"{value:{width}.{DECIMAL_PRECISION}f}" for value in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an integer."""
    arr = np.atleast_2d(np.asarray(A, dtype=float))
    if arr.size == 0:
        return 0
    return int(np.linalg.matrix_rank(arr, tol=RANK_TOLERANCE))
