"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np


def print_array(A):
    """Print only the values of A to stdout, one row per line."""
    arr = np.asarray(A, dtype=float)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    if arr.size == 0:
        print("")
        return
    for row in arr:
        print("  ".join(f"{value:12.6f}" for value in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A."""
    arr = np.asarray(A, dtype=float)
    if arr.size == 0:
        return 0
    return int(np.linalg.matrix_rank(arr))
