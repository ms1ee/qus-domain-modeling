"""Auxiliary matrix functions: formatted output and rank computation."""

import numpy as np


def print_array(A):
    """Print only the values of matrix A to stdout, one row per line."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    for row in A:
        print("  ".join("%12.6f" % v for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    return int(np.linalg.matrix_rank(A))
