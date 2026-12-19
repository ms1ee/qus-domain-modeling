"""Auxiliary computations: formatted matrix output and rank calculation."""

import numpy as np


def print_array(A):
    """Print only the values of matrix A to stdout with consistent precision."""
    M = np.atleast_2d(np.asarray(A, dtype=float))
    for row in M:
        print("  ".join(f"{v:12.6f}" for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    M = np.atleast_2d(np.asarray(A, dtype=float))
    return int(np.linalg.matrix_rank(M))
