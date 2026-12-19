"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np


def print_array(A):
    """Print only the values of A with a consistent number of decimals."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    for row in A:
        print(" ".join(f"{x:12.4f}" for x in row))


def print_array_full(A):
    """Print the values of A at full floating-point precision."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    for row in A:
        print(" ".join(repr(float(x)) for x in row))


def rank_of_matrix(A):
    """Return the numerical rank of A as an int."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    return int(np.linalg.matrix_rank(A))
