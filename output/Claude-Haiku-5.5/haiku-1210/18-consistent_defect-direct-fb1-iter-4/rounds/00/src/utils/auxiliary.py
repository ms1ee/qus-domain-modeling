"""Auxiliary matrix utilities: formatted output and rank computation."""

import numpy as np


def print_array(A):
    """Print only the values of matrix A to stdout with consistent precision."""
    A = np.asarray(A, dtype=float)
    if A.ndim == 0:
        A = A.reshape(1, 1)
    elif A.ndim == 1:
        A = A.reshape(1, -1)
    for row in A:
        # Adding 0.0 converts negative zero to positive zero for clean output.
        print("  ".join(f"{float(v) + 0.0:12.6f}" for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    A = np.asarray(A, dtype=float)
    if A.size == 0:
        return 0
    return int(np.linalg.matrix_rank(A))
