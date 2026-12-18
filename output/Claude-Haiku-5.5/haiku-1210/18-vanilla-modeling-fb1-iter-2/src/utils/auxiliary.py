"""Auxiliary helpers: formatted output and matrix rank."""

import sys

import numpy as np

DECIMAL_PRECISION = 4


def print_array(A):
    """Print only the values of matrix A to stdout with consistent precision."""
    arr = np.atleast_2d(np.asarray(A, dtype=float))
    width = DECIMAL_PRECISION + 6
    for row in arr:
        cells = []
        for value in row:
            # Adding 0.0 turns -0.0 into 0.0 for clean output.
            cells.append(f"{float(value) + 0.0:{width}.{DECIMAL_PRECISION}f}")
        print(" ".join(cells))
    sys.stdout.flush()


def rank_of_matrix(A):
    """Return the numerical rank of matrix A using singular values."""
    arr = np.asarray(A, dtype=float)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    if arr.size == 0:
        return 0
    s = np.linalg.svd(arr, compute_uv=False)
    if s.size == 0 or s[0] == 0.0:
        return 0
    tol = max(arr.shape) * np.finfo(float).eps * s[0]
    return int(np.sum(s > tol))
