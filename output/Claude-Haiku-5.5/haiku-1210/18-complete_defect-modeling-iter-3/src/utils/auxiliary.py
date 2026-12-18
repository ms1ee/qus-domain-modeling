"""Auxiliary computations: formatted output and matrix rank."""
import numpy as np


DEFAULT_PRECISION = 4


def print_array(A):
    """Print only the values of matrix A to stdout, one row per line."""
    matrix = np.atleast_2d(np.asarray(A, dtype=float))
    for row in matrix:
        print("  ".join(f"{value:12.{DEFAULT_PRECISION}f}" for value in row))


def rank_of_matrix(A) -> int:
    """Return the numerical rank of matrix A."""
    matrix = np.atleast_2d(np.asarray(A, dtype=float))
    if matrix.size == 0:
        return 0
    return int(np.linalg.matrix_rank(matrix))
