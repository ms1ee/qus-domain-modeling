"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np


DEFAULT_PRECISION = 4


def print_array(A, precision=DEFAULT_PRECISION):
    """Print only the values of matrix A to stdout, one row per line."""
    matrix = np.asarray(A, dtype=float)
    if matrix.ndim == 1:
        matrix = matrix.reshape(1, -1)
    fmt = f"{{:>{precision + 6}.{precision}f}}"
    for row in matrix:
        print("  ".join(fmt.format(value) for value in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    matrix = np.asarray(A, dtype=float)
    if matrix.size == 0:
        return 0
    return int(np.linalg.matrix_rank(matrix))
