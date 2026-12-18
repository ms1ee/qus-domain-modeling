"""Auxiliary computations: matrix printing and rank calculation."""

import numpy as np

# Decimal places used for formatted matrix output.
DECIMAL_PRECISION = 4

# Relative tolerance factor used for rank determination.
RANK_TOLERANCE_FACTOR = None  # None -> numpy's standard (max(m, n) * eps * sigma_max)


def print_array(A):
    """Print only the values of A to stdout with consistent decimal precision."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    fmt = f"{{:>{DECIMAL_PRECISION + 8}.{DECIMAL_PRECISION}f}}"
    for row in A:
        print(" ".join(fmt.format(v) for v in row))


def rank_of_matrix(A) -> int:
    """Return the numerical rank of A computed from its singular values."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    if A.size == 0:
        return 0
    s = np.linalg.svd(A, compute_uv=False)
    if RANK_TOLERANCE_FACTOR is None:
        tol = max(A.shape) * np.finfo(float).eps * s[0]
    else:
        tol = RANK_TOLERANCE_FACTOR * s[0]
    return int(np.sum(s > tol))
