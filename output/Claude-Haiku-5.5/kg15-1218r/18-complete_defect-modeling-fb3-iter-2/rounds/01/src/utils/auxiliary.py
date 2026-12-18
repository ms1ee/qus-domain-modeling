"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np


def print_array(A):
    """Print only the values of matrix A to stdout, one row per line.

    Every value is formatted identically (fixed 6 decimals), separated by a
    single space, with no leading or trailing padding.
    """
    arr = np.atleast_2d(np.asarray(A, dtype=float))
    for row in arr:
        print(" ".join(f"{float(v) + 0.0:.6f}" for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A."""
    arr = np.asarray(A, dtype=float)
    if arr.size == 0:
        return 0
    return int(np.linalg.matrix_rank(arr))
