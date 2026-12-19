"""Auxiliary computations: matrix printing and rank calculation."""

import numpy as np

DECIMAL_PRECISION = 6


def print_array(A):
    """Print only the values of A to stdout with consistent decimal precision."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    for row in A:
        print("  ".join(f"{value:.{DECIMAL_PRECISION}f}" for value in row))


def rank_of_matrix(A):
    """Return the numerical rank of A as an int."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    return int(np.linalg.matrix_rank(A))
