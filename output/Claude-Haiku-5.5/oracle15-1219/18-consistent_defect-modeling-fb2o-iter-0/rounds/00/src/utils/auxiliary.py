"""Auxiliary computations and output formatting."""

import numpy as np

DECIMAL_PRECISION = 6


def print_array(A):
    """Print only the values of matrix A to stdout with consistent decimal precision."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    width = DECIMAL_PRECISION + 8
    for row in A:
        print("  ".join(f"{value:{width}.{DECIMAL_PRECISION}f}" for value in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    if A.size == 0:
        return 0
    return int(np.linalg.matrix_rank(A))
