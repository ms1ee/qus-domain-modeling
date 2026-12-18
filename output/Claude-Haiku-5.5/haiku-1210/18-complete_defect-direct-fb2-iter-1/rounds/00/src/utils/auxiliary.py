"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np


def print_array(A):
    """Print only the values of matrix A to stdout, formatted as aligned rows."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    if A.size == 0:
        return
    for row in A:
        print("  ".join(f"{float(v):12.6f}" for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    return int(np.linalg.matrix_rank(A))
