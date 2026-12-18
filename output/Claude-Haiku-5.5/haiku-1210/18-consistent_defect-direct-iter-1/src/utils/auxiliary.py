"""Auxiliary computations and formatted output for matrices."""

import numpy as np

DECIMALS = 4


def print_array(A):
    """Print only the values of matrix A to stdout with consistent precision."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    for row in A:
        print("  ".join("%.*f" % (DECIMALS, v) for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    return int(np.linalg.matrix_rank(A))
