"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np

DECIMAL_PRECISION = 4
COLUMN_SEPARATOR = "  "


def print_array(A):
    """Print only the values of A to stdout, one row per line."""
    M = np.atleast_2d(np.asarray(A, dtype=float))
    width = DECIMAL_PRECISION + 6
    for row in M:
        print(COLUMN_SEPARATOR.join(f"{x:{width}.{DECIMAL_PRECISION}f}" for x in row))


def rank_of_matrix(A):
    """Return the numerical rank of A as an int."""
    M = np.atleast_2d(np.asarray(A, dtype=float))
    return int(np.linalg.matrix_rank(M))
