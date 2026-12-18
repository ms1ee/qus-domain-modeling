"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np


DECIMAL_PLACES = 4


def print_array(A):
    """Print only the values of matrix A to stdout, one row per line.

    Values are formatted with a fixed number of decimal places.
    """
    A = np.atleast_2d(np.asarray(A, dtype=float))
    for row in A:
        cells = []
        for x in row:
            value = float(round(float(x), DECIMAL_PLACES)) + 0.0  # avoid "-0.0"
            cells.append(f"{value:12.{DECIMAL_PLACES}f}")
        print("".join(cells))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    return int(np.linalg.matrix_rank(A))
