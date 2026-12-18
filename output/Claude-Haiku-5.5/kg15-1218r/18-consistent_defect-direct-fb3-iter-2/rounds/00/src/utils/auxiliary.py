"""Auxiliary helpers: formatted matrix output and rank computation."""

import numpy as np


DISPLAY_PRECISION = 4


def print_array(A):
    """Print only the values of matrix A, with consistent decimal precision."""
    M = np.asarray(A, dtype=float)
    if M.ndim == 1:
        M = M.reshape(1, -1)
    for row in M:
        cells = []
        for v in row:
            # Adding 0.0 converts -0.0 into 0.0 for cleaner output.
            cells.append(f"{float(v) + 0.0:>12.{DISPLAY_PRECISION}f}")
        print(" ".join(cells))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    M = np.asarray(A, dtype=float)
    if M.size == 0:
        return 0
    return int(np.linalg.matrix_rank(M))
