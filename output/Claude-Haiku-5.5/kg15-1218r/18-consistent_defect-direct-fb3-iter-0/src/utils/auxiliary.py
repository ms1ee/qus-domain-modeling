import numpy as np


def print_array(A):
    """Print only the values of A to stdout with consistent decimal precision."""
    M = np.atleast_2d(np.asarray(A, dtype=float))
    for row in M:
        cells = []
        for x in row:
            value = 0.0 if abs(x) < 5e-5 else float(x)
            cells.append(f"{value:12.4f}")
        print("".join(cells))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A."""
    M = np.atleast_2d(np.asarray(A, dtype=float))
    return int(np.linalg.matrix_rank(M))
