"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np

DEFAULT_PRINT_PRECISION = 4


def print_array(A):
    """Print only the values of A to stdout, one row per line, with fixed decimal precision."""
    A = np.asarray(A, dtype=float)
    if A.ndim == 1:
        A = A.reshape(1, -1)
    threshold = 0.5 * 10 ** (-DEFAULT_PRINT_PRECISION)
    for row in A:
        cells = []
        for value in row:
            v = float(value)
            if abs(v) < threshold:
                v = 0.0
            cells.append(f"{v:.{DEFAULT_PRINT_PRECISION}f}")
        print("  ".join(cells))


def rank_of_matrix(A, tolerance=None):
    """Return the numerical rank of A computed from its singular values."""
    A = np.asarray(A, dtype=float)
    if A.size == 0:
        return 0
    s = np.linalg.svd(A, compute_uv=False)
    if s.size == 0:
        return 0
    if tolerance is None:
        tolerance = max(A.shape) * np.finfo(float).eps * float(s[0])
    return int(np.sum(s > tolerance))
