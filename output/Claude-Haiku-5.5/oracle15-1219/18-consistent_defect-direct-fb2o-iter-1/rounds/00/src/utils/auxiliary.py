import numpy as np


def print_array(A):
    """Print only the values of A, one row per line, with 6 decimal places."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    for row in A:
        cells = []
        for v in row:
            value = 0.0 if abs(v) < 5e-7 else float(v)
            cells.append(f"{value:.6f}")
        print("  ".join(cells))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    return int(np.linalg.matrix_rank(A))
