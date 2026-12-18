"""Auxiliary matrix utilities: formatted output and rank computation."""

import numpy as np


def print_array(A):
    """Print only the values of matrix A, formatted with 4 decimal places."""
    M = np.atleast_2d(np.asarray(A, dtype=float))
    for row in M:
        print("  ".join(f"{float(x) + 0.0:12.4f}" for x in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    M = np.atleast_2d(np.asarray(A, dtype=float))
    return int(np.linalg.matrix_rank(M))
