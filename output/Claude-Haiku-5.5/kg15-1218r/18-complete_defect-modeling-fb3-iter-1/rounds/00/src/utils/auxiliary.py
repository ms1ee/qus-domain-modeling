"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np

PRECISION = 4
_COLUMN_WIDTH = 12


def print_array(A):
    """Print only the values of matrix A to stdout, formatted row by row."""
    M = np.atleast_2d(np.asarray(A, dtype=float))
    for row in M:
        print("  ".join(f"{value:>{_COLUMN_WIDTH}.{PRECISION}f}" for value in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    M = np.atleast_2d(np.asarray(A, dtype=float))
    if M.size == 0:
        return 0
    return int(np.linalg.matrix_rank(M))
