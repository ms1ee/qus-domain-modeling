import numpy as np


def print_array(A, precision=6):
    """
    Print only the values of matrix A to stdout, one row per line.

    precision: number of decimal places (consistent formatting). If None,
    values are printed at full floating-point precision.
    """
    A = np.asarray(A, dtype=float)
    if A.ndim == 1:
        A = A.reshape(1, -1)
    for row in A:
        if precision is None:
            cells = [repr(float(x)) for x in row]
        else:
            cells = [f"{float(x):.{precision}f}" for x in row]
        print(" ".join(cells))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A."""
    A = np.asarray(A, dtype=float)
    if A.size == 0:
        return 0
    if A.ndim == 1:
        A = A.reshape(1, -1)
    return int(np.linalg.matrix_rank(A))
