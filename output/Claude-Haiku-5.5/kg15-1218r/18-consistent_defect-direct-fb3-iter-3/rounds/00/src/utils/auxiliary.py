"""Auxiliary matrix utilities: formatted printing and rank computation."""

import numpy as np


def print_array(A):
    """Print only the values of matrix A to stdout with consistent precision."""
    A = np.asarray(A, dtype=float)
    if A.ndim == 1:
        A = A.reshape(1, -1)
    for row in A:
        print("  ".join(f"{value: .6f}" for value in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    A = np.asarray(A, dtype=float)
    if A.size == 0:
        return 0
    return int(np.linalg.matrix_rank(A))
