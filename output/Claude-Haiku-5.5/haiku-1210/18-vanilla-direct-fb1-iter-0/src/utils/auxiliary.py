"""Auxiliary matrix utilities: formatted output and rank computation."""

import numpy as np

_FIELD_WIDTH = 12
_DECIMALS = 6


def print_array(A):
    """Print only the values of matrix A, one row per line, with fixed precision."""
    A = np.asarray(A, dtype=float)
    if A.ndim == 1:
        A = A.reshape(1, -1)
    for row in A:
        print("  ".join(f"{float(x) + 0.0:{_FIELD_WIDTH}.{_DECIMALS}f}" for x in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    A = np.asarray(A, dtype=float)
    if A.size == 0:
        return 0
    return int(np.linalg.matrix_rank(A))
