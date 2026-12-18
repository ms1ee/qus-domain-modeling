"""Auxiliary computations: formatted output and rank calculation."""

import numpy as np


def print_array(A):
    """Print only the values of A to stdout, one matrix row per line."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    for row in A:
        print("  ".join(f"{v:12.6f}" for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    return int(np.linalg.matrix_rank(A))
