"""Auxiliary computation: formatted output and matrix rank."""

import numpy as np


DECIMAL_PLACES = 4


def print_array(A):
    """Print only the values of matrix A to stdout, one row per line."""
    A = np.asarray(A, dtype=float)
    if A.ndim == 1:
        A = A.reshape(1, -1)
    for row in A:
        print("  ".join("%12.*f" % (DECIMAL_PLACES, v) for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    A = np.asarray(A, dtype=float)
    if A.size == 0:
        return 0
    return int(np.linalg.matrix_rank(A))
