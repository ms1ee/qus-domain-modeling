"""Auxiliary computations: formatted matrix output and rank calculation."""

import numpy as np

DECIMAL_PLACES = 6


def print_array(A):
    """Print only the values of matrix A to stdout with consistent decimal precision."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    width = DECIMAL_PLACES + 8
    for row in A:
        cells = []
        for v in row:
            value = float(v)
            if abs(value) < 0.5 * 10 ** (-DECIMAL_PLACES):
                value = 0.0  # avoid printing "-0.000000"
            cells.append(f"{value:{width}.{DECIMAL_PLACES}f}")
        print(" ".join(cells))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an integer."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    return int(np.linalg.matrix_rank(A))
