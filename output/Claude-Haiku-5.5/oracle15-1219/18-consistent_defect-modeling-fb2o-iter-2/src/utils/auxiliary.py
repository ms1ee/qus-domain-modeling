"""Auxiliary computations: formatted output and rank calculation."""
import numpy as np

DECIMAL_PRECISION = 4


def print_array(A):
    """Print only the values of A to stdout with consistent decimal precision."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    for row in A:
        cells = [f"{(v + 0.0):{8 + DECIMAL_PRECISION}.{DECIMAL_PRECISION}f}" for v in row]
        print(" ".join(cells))


def rank_of_matrix(A):
    """Return the numerical rank of A as an int."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    return int(np.linalg.matrix_rank(A))
