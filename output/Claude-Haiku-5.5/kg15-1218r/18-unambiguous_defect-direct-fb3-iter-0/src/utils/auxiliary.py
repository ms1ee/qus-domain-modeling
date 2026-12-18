"""Auxiliary helpers: formatted output and rank computation."""

import numpy as np


def print_array(A):
    """Print only the values of matrix A, formatted with 4 decimals."""
    M = np.atleast_2d(np.asarray(A, dtype=float))
    for row in M:
        cells = []
        for v in row:
            v = float(v)
            if round(v, 4) == 0.0:
                v = 0.0  # avoid printing negative zero
            cells.append(f"{v:12.4f}")
        print("".join(cells))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    M = np.atleast_2d(np.asarray(A, dtype=float))
    if M.size == 0:
        return 0
    return int(np.linalg.matrix_rank(M))
