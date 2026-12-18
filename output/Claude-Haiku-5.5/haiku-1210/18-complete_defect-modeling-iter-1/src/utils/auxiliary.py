"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np


def print_array(A, precision=6):
    """Print only the values of A to stdout, one row per line."""
    A = np.asarray(A, dtype=float)
    if A.ndim == 1:
        A = A.reshape(1, -1)
    for row in A:
        print("  ".join(f"{v: .{precision}f}" for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of A."""
    A = np.asarray(A, dtype=float)
    if A.size == 0:
        return 0
    return int(np.linalg.matrix_rank(A))
