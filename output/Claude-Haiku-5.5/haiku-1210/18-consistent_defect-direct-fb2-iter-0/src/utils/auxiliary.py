"""Auxiliary matrix utilities: printing and rank computation."""

import numpy as np


def print_array(A, precision=4):
    """Print only the values of matrix A to stdout, one row per line.

    All values use the same fixed number of decimal places.
    """
    A = np.atleast_2d(np.asarray(A, dtype=float))
    fmt = f"{{:.{precision}f}}"
    for row in A:
        print(" ".join(fmt.format(float(v)) for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    return int(np.linalg.matrix_rank(A))
