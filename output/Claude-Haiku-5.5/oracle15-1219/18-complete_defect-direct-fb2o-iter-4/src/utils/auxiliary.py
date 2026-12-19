"""Auxiliary functions: formatted output and matrix rank."""

import numpy as np


def print_array(A):
    """Print only the values of matrix A to stdout, formatted row by row."""
    M = np.atleast_2d(np.asarray(A, dtype=float))
    for row in M:
        print("  ".join(f"{value:12.6f}" for value in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A."""
    M = np.atleast_2d(np.asarray(A, dtype=float))
    return int(np.linalg.matrix_rank(M))
