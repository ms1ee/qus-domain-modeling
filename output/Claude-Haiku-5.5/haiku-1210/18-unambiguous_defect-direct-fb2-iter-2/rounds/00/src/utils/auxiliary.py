"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np


DECIMAL_PLACES = 4


def print_array(A):
    """Print only the values of A to stdout, formatted to fixed decimal precision."""
    M = np.asarray(A, dtype=float)
    if M.ndim == 1:
        M = M.reshape(1, -1)
    width = DECIMAL_PLACES + 6
    for row in M:
        cells = []
        for x in row:
            value = float(x)
            if abs(value) < 0.5 * 10 ** (-DECIMAL_PLACES):
                value = 0.0
            cells.append(f"{value:{width}.{DECIMAL_PLACES}f}")
        print(" ".join(cells))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    M = np.asarray(A, dtype=float)
    if M.size == 0:
        return 0
    if M.ndim == 1:
        M = M.reshape(1, -1)
    return int(np.linalg.matrix_rank(M))
