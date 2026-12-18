"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np


def print_array(A, precision=4):
    """Print only the values of A, row by row, with consistent decimal precision."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    threshold = 0.5 * 10 ** (-precision)
    width = precision + 6
    for row in A:
        cells = []
        for v in row:
            value = float(v)
            if abs(value) < threshold:
                value = 0.0  # avoid printing negative zero
            cells.append(f"{value:{width}.{precision}f}")
        print(" ".join(cells))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    if A.size == 0:
        return 0
    return int(np.linalg.matrix_rank(A))
