"""Auxiliary helpers: matrix printing and rank computation."""

import numpy as np

from config import DECIMAL_PRECISION


def print_array(A):
    """Print only the values of matrix A, one row per line, to stdout."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    fmt = f"{{:.{DECIMAL_PRECISION}f}}"
    for row in A:
        print("  ".join(fmt.format(v) for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an integer."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    return int(np.linalg.matrix_rank(A))
