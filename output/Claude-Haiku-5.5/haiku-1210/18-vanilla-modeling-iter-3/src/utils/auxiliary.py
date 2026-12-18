"""Auxiliary computations: formatted output and matrix rank."""

import sys

import numpy as np

DECIMAL_PRECISION = 4


def _format_value(value, precision=DECIMAL_PRECISION):
    """Format a number with fixed decimal precision, avoiding '-0.0000'."""
    text = f"{value:.{precision}f}"
    if float(text) == 0.0:
        text = f"{0.0:.{precision}f}"
    return text


def print_array(A):
    """Print only the values of matrix A to stdout, one row per line,
    with a consistent number of decimal places."""
    A = np.asarray(A, dtype=float)
    if A.ndim == 1:
        A = A.reshape(1, -1)
    if A.ndim != 2:
        raise ValueError("print_array expects a one- or two-dimensional array.")
    for row in A:
        print("  ".join(_format_value(v) for v in row))
    sys.stdout.flush()


def rank_of_matrix(A) -> int:
    """Return the numerical rank of A (via singular values)."""
    A = np.asarray(A, dtype=float)
    if A.size == 0:
        return 0
    if A.ndim == 1:
        A = A.reshape(1, -1)
    s = np.linalg.svd(A, compute_uv=False)
    if s.size == 0 or s[0] == 0.0:
        return 0
    tol = max(A.shape) * np.finfo(float).eps * s[0]
    return int(np.sum(s > tol))
