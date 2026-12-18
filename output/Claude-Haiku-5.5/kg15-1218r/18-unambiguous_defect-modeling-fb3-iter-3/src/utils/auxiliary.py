"""Auxiliary helpers: formatted output and rank computation."""

import numpy as np

DECIMAL_PRECISION = 4


def print_array(A):
    """Print only the values of matrix A to stdout, formatted with fixed precision."""
    A = np.asarray(A, dtype=float)
    if A.ndim == 1:
        A = A.reshape(1, -1)
    if A.ndim != 2:
        raise ValueError("print_array expects a 1-D or 2-D array.")
    width = DECIMAL_PRECISION + 8
    for row in A:
        print(" ".join(f"{value:{width}.{DECIMAL_PRECISION}f}" for value in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A."""
    A = np.asarray(A, dtype=float)
    if A.size == 0:
        return 0
    return int(np.linalg.matrix_rank(A))
