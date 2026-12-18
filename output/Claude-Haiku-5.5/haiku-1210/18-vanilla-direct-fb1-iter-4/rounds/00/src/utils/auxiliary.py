"""Auxiliary matrix utilities: formatted output and rank computation."""
import numpy as np

PRECISION = 4
FIELD_WIDTH = 10


def print_array(A):
    """Print only the values of matrix A, one row per line, with fixed precision."""
    M = np.atleast_2d(np.asarray(A, dtype=float))
    for row in M:
        cells = []
        for v in row:
            value = round(float(v), PRECISION) + 0.0  # normalise -0.0 to 0.0
            cells.append(f"{value:>{FIELD_WIDTH}.{PRECISION}f}")
        print(" ".join(cells))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    M = np.atleast_2d(np.asarray(A, dtype=float))
    if M.size == 0:
        return 0
    return int(np.linalg.matrix_rank(M))
