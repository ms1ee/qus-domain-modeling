"""Auxiliary computations: formatted output and matrix rank."""
import numpy as np


def print_array(A):
    """Print only the values of matrix A to stdout, one row per line."""
    arr = np.atleast_2d(np.asarray(A, dtype=float))
    for row in arr:
        print("  ".join(f"{value:12.6f}" for value in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    arr = np.atleast_2d(np.asarray(A, dtype=float))
    return int(np.linalg.matrix_rank(arr))
