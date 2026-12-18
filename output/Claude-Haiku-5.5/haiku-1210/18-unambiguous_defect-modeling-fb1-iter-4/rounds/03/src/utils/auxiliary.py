"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np

DECIMAL_PRECISION = 4


def print_array(A):
    """Print only the values of matrix A, one row per line, with fixed precision."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    if A.size == 0:
        return
    threshold = 0.5 * 10 ** (-DECIMAL_PRECISION)
    for row in A:
        cells = []
        for value in row:
            v = float(value)
            if abs(v) < threshold:
                v = 0.0
            cells.append(f"{v:.{DECIMAL_PRECISION}f}")
        print("  ".join(cells))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A using singular values."""
    A = np.asarray(A, dtype=float)
    if A.size == 0:
        return 0
    s = np.linalg.svd(A, compute_uv=False)
    if s.size == 0:
        return 0
    tol = max(A.shape) * np.finfo(float).eps * s[0]
    return int(np.sum(s > tol))
</content>
