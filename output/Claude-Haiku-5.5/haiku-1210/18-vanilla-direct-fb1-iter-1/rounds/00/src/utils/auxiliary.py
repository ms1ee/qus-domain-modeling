"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np


DECIMALS = 4


def print_array(A):
    """Print only the values of matrix A with consistent decimal precision."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    width = DECIMALS + 6
    for row in A:
        print("  ".join(f"{value:{width}.{DECIMALS}f}" for value in row))


def rank_of_matrix(A) -> int:
    """Return the numerical rank of matrix A."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    return int(np.linalg.matrix_rank(A))
