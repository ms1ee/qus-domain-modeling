"""Auxiliary computations and formatted output for matrices."""
import numpy as np


PRECISION = 4


def print_array(A):
    """Print only the values of A to stdout, one matrix row per line."""
    M = np.atleast_2d(np.asarray(A, dtype=float))
    if M.size == 0:
        return
    width = PRECISION + 8
    for row in M:
        cells = []
        for x in row:
            value = float(x)
            if abs(value) < 0.5 * 10 ** (-PRECISION):
                value = 0.0
            cells.append(f"{value:{width}.{PRECISION}f}")
        print("  ".join(cells))


def rank_of_matrix(A):
    """Return the numerical rank of A as an int."""
    M = np.asarray(A, dtype=float)
    if M.size == 0:
        return 0
    return int(np.linalg.matrix_rank(M))
