"""Auxiliary computations and formatted output for matrices."""

import numpy as np


DECIMAL_PRECISION = 4


def print_array(A):
    """Print only the values of A to stdout with consistent decimal precision."""
    matrix = np.atleast_2d(np.asarray(A, dtype=float))
    fmt = "{:." + str(DECIMAL_PRECISION) + "f}"
    for row in matrix:
        print("  ".join(fmt.format(v) for v in row))


def print_array_full(A):
    """Print the values of A to stdout at full floating-point precision."""
    matrix = np.atleast_2d(np.asarray(A, dtype=float))
    for row in matrix:
        print("  ".join(repr(float(v)) for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of A as an int."""
    matrix = np.atleast_2d(np.asarray(A, dtype=float))
    return int(np.linalg.matrix_rank(matrix))
