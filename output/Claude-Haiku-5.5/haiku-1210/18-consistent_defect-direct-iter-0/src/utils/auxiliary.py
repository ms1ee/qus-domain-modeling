"""Auxiliary computations and formatted output for matrices."""

import numpy as np

# Number of decimal places used when printing matrix values.
PRECISION = 6


def print_array(A):
    """Print only the values of A to stdout, with consistent decimal precision."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    for row in A:
        print("".join(f"{value:14.{PRECISION}f}" for value in row))


def rank_of_matrix(A):
    """Return the numerical rank of A."""
    A = np.asarray(A, dtype=float)
    return int(np.linalg.matrix_rank(A))
