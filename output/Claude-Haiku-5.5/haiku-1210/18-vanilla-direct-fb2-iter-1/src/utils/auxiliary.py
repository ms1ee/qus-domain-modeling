"""Auxiliary computations: formatted output and matrix rank."""
import numpy as np

_DECIMALS = 4


def print_array(A):
    """Print only the values of A to stdout, with consistent precision."""
    A = np.asarray(A, dtype=float)
    if A.ndim == 1:
        A = A.reshape(1, -1)
    width = _DECIMALS + 6
    for row in A:
        cells = []
        for v in row:
            v = float(v)
            if abs(v) < 0.5 * 10 ** (-_DECIMALS):
                v = 0.0  # avoid printing -0.0000
            cells.append(f"{v:{width}.{_DECIMALS}f}")
        print(" ".join(cells))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A."""
    A = np.asarray(A, dtype=float)
    if A.size == 0:
        return 0
    return int(np.linalg.matrix_rank(A))
