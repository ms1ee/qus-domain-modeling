"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np

DEFAULT_PRECISION = 4


def format_array(A, precision=DEFAULT_PRECISION):
    """Return the values of A as text with a fixed number of decimals."""
    M = np.atleast_2d(np.asarray(A, dtype=float))
    if M.ndim != 2:
        raise ValueError("only 1-D or 2-D arrays can be formatted")
    rounded = np.round(M, precision) + 0.0  # + 0.0 turns -0.0 into 0.0
    width = precision + 8
    lines = []
    for row in rounded:
        lines.append(" ".join(f"{v:{width}.{precision}f}" for v in row))
    return "\n".join(lines)


def print_array(A):
    """Print only the values of A to stdout."""
    print(format_array(A))


def rank_of_matrix(A, tol=None):
    """Return the numerical rank of A.

    If tol is None, numpy's default tolerance is used; otherwise singular
    values greater than tol are counted.
    """
    M = np.atleast_2d(np.asarray(A, dtype=float))
    if M.size == 0:
        return 0
    if tol is None:
        return int(np.linalg.matrix_rank(M))
    s = np.linalg.svd(M, compute_uv=False)
    return int(np.sum(s > tol))
