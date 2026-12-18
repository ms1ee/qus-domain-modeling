"""Auxiliary computations: matrix output formatting and rank."""

import numpy as np


_DECIMALS = 4
_WIDTH = 10


def print_array(A):
    """Print only the values of matrix A to stdout, one row per line.

    All values use the same fixed number of decimal places.
    """
    arr = np.atleast_2d(np.asarray(A, dtype=float))
    threshold = 0.5 * 10 ** (-_DECIMALS)
    for row in arr:
        cells = []
        for value in row:
            v = float(value)
            if abs(v) < threshold:
                v = 0.0  # avoid printing "-0.0000"
            cells.append(f"{v:{_WIDTH}.{_DECIMALS}f}")
        print("  ".join(cells))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    return int(np.linalg.matrix_rank(np.asarray(A, dtype=float)))
