"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np


def print_array(A):
    """Print only the values of matrix A to stdout, one row per line."""
    arr = np.atleast_2d(np.asarray(A, dtype=float))
    for row in arr:
        print("  ".join(f"{float(v) + 0.0:12.6g}" for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A."""
    arr = np.asarray(A, dtype=float)
    if arr.size == 0:
        return 0
    return int(np.linalg.matrix_rank(arr))
