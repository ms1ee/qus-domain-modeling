"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np

DECIMAL_PLACES = 4


def print_array(A):
    """Print only the values of A to stdout, with consistent decimal precision."""
    A = np.asarray(A, dtype=float)
    if A.ndim == 0:
        print(f"{float(A):.{DECIMAL_PLACES}f}")
        return
    if A.ndim == 1:
        A = A.reshape(1, -1)
    if A.size == 0:
        return
    for row in A:
        print(" ".join(f"{val:.{DECIMAL_PLACES}f}" for val in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    A = np.asarray(A, dtype=float)
    if A.size == 0:
        return 0
    return int(np.linalg.matrix_rank(A))
