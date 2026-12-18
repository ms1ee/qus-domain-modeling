"""Auxiliary computations: formatted output and rank calculation."""

import numpy as np

DEFAULT_PRECISION = 6


def print_array(A, precision=DEFAULT_PRECISION):
    """Print only the values of A to stdout.

    precision: number of decimal places (consistent formatting), or None to
    print values at full floating-point precision (repr).
    """
    A = np.asarray(A, dtype=float)
    if A.ndim == 1:
        A = A.reshape(1, -1)
    for row in A:
        if precision is None:
            cells = [repr(float(v)) for v in row]
        else:
            cells = [f"{float(v):.{precision}f}" for v in row]
        print("  ".join(cells))


def rank_of_matrix(A) -> int:
    """Return the numerical rank of A."""
    A = np.asarray(A, dtype=float)
    if A.ndim == 1:
        A = A.reshape(1, -1)
    if A.size == 0:
        return 0
    return int(np.linalg.matrix_rank(A))
