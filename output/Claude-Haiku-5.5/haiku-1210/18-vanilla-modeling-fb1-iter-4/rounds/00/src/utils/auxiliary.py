"""Auxiliary helpers: formatted array output and rank calculation."""

import numpy as np

DECIMAL_PRECISION = 4
RANK_TOLERANCE = 1e-10


def format_array(A, precision=DECIMAL_PRECISION):
    """Return the lines of a consistently formatted matrix (values only)."""
    M = np.atleast_2d(np.asarray(A, dtype=float))
    M = np.round(M, precision) + 0.0  # normalise negative zero
    cells = [[f"{value:.{precision}f}" for value in row] for row in M]
    if not cells:
        return []
    width = max(len(cell) for row in cells for cell in row)
    return ["  ".join(cell.rjust(width) for cell in row) for row in cells]


def print_array(A):
    """Print only the values of matrix A to stdout."""
    for line in format_array(A):
        print(line)


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an integer."""
    M = np.atleast_2d(np.asarray(A, dtype=float))
    if M.size == 0:
        return 0
    return int(np.linalg.matrix_rank(M, tol=RANK_TOLERANCE))
