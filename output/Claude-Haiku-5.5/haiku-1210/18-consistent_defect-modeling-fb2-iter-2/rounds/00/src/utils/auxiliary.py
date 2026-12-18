"""Auxiliary helpers: matrix printing and rank computation."""

import numpy as np


def print_array(A):
    """Print only the values of matrix A to stdout, one row per line.

    Values are printed at full floating-point precision (shortest
    round-trip representation).
    """
    M = np.asarray(A, dtype=float)
    if M.ndim == 1:
        M = M.reshape(1, -1)
    for row in M:
        print("  ".join(repr(float(v)) for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    M = np.asarray(A, dtype=float)
    if M.size == 0:
        return 0
    return int(np.linalg.matrix_rank(M))
