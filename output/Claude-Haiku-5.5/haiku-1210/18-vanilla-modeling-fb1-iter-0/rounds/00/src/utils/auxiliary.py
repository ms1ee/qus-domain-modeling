"""Auxiliary functions: formatted output and rank calculation."""

import numpy as np

DECIMAL_PRECISION = 4


def _clean(value):
    """Avoid printing negative zero for values that round to zero."""
    if abs(value) < 0.5 * 10 ** (-DECIMAL_PRECISION):
        return 0.0
    return value


def print_array(A):
    """Print only the values of matrix A to stdout with consistent precision."""
    M = np.atleast_2d(np.asarray(A, dtype=float))
    width = DECIMAL_PRECISION + 8
    for row in M:
        print("  ".join(f"{_clean(float(v)):{width}.{DECIMAL_PRECISION}f}" for v in row))


class RankCalculator:
    """Computes matrix rank using singular values."""

    def __init__(self, tolerance=None):
        self.tolerance = tolerance

    def rank(self, A):
        M = np.atleast_2d(np.asarray(A, dtype=float))
        if M.size == 0:
            return 0
        s = np.linalg.svd(M, compute_uv=False)
        if s.size == 0:
            return 0
        if self.tolerance is None:
            tol = max(M.shape) * np.finfo(float).eps * s[0]
        else:
            tol = float(self.tolerance)
        return int(np.sum(s > tol))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A."""
    return RankCalculator().rank(A)
