import numpy as np


DISPLAY_PRECISION = 4


def print_array(A):
    """Print only the values of matrix A to stdout with consistent decimal precision."""
    M = np.atleast_2d(np.asarray(A, dtype=float))
    threshold = 0.5 * 10 ** (-DISPLAY_PRECISION)
    for row in M:
        cells = []
        for value in row:
            v = 0.0 if abs(value) < threshold else float(value)
            cells.append(f"{v:.{DISPLAY_PRECISION}f}")
        print("  ".join(cells))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    M = np.atleast_2d(np.asarray(A, dtype=float))
    if M.size == 0:
        return 0
    return int(np.linalg.matrix_rank(M))
