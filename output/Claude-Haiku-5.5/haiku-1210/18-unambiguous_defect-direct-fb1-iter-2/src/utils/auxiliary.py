import numpy as np


def print_array(A):
    """Print only the values of matrix A, one row per line, with 4 decimal places."""
    A = np.asarray(A, dtype=float)
    if A.ndim == 1:
        A = A.reshape(1, -1)
    for row in A:
        cells = []
        for x in row:
            val = 0.0 if abs(x) < 5e-5 else float(x)
            cells.append("%12.4f" % val)
        print(" ".join(cells))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A."""
    A = np.asarray(A, dtype=float)
    if A.size == 0:
        return 0
    return int(np.linalg.matrix_rank(A))
