"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np


def print_array(A):
    """Print only the values of A to stdout, one row per line."""
    M = np.atleast_2d(np.asarray(A, dtype=float))
    M = np.where(np.abs(M) < 1e-10, 0.0, M)
    for row in M:
        print("  ".join(f"{value:12.6f}" for value in row))


def rank_of_matrix(A):
    """Return the numerical rank of A as an int."""
    M = np.atleast_2d(np.asarray(A, dtype=float))
    if M.size == 0:
        return 0
    return int(np.linalg.matrix_rank(M))
