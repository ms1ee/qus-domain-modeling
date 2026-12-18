"""Auxiliary helpers: matrix printing and rank computation."""

import numpy as np


def print_array(A):
    """Print only the values of matrix A to stdout, one row per line."""
    M = np.asarray(A, dtype=float)
    if M.ndim == 1:
        M = M.reshape(1, -1)
    for row in M:
        print("  ".join("%12.6f" % value for value in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    M = np.asarray(A, dtype=float)
    if M.ndim == 1:
        M = M.reshape(1, -1)
    if M.size == 0:
        return 0
    return int(np.linalg.matrix_rank(M))
