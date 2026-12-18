"""Auxiliary helpers: formatted output and rank computation."""

import numpy as np


def print_array(A):
    """Print only the values of matrix A to stdout, one row per line."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    for row in A:
        print("  ".join(f"{float(v) + 0.0:12.6f}" for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    if A.size == 0:
        return 0
    return int(np.linalg.matrix_rank(A))
