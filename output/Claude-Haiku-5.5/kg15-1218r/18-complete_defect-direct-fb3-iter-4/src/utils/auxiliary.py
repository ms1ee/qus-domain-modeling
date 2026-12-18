"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np


def print_array(A):
    """Print only the values of matrix A to stdout, one row per line."""
    M = np.asarray(A, dtype=float)
    if M.ndim == 1:
        M = M.reshape(1, -1)
    for row in M:
        print("  ".join(f"{value:12.6f}" for value in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A."""
    M = np.asarray(A, dtype=float)
    if M.size == 0:
        return 0
    return int(np.linalg.matrix_rank(M))
