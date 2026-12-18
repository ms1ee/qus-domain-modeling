"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np

DECIMAL_PLACES = 6


def print_array(A):
    """Print only the values of matrix A to stdout, formatted to fixed precision."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    rounded = np.round(A, DECIMAL_PLACES) + 0.0  # normalize -0.0
    for row in rounded:
        print("  ".join(f"{v:>12.{DECIMAL_PLACES}f}" for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    return int(np.linalg.matrix_rank(A))
