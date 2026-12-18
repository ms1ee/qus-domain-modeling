"""Auxiliary matrix utilities: formatted output and rank computation."""

import numpy as np

_FIELD_WIDTH = 12
_DECIMALS = 6


def print_array(A):
    """Print only the values of A to stdout, one row per line, with fixed precision."""
    arr = np.asarray(A, dtype=float)
    if arr.ndim == 0:
        arr = arr.reshape(1, 1)
    elif arr.ndim == 1:
        arr = arr.reshape(1, -1)
    for row in arr:
        print("  ".join(f"{v:{_FIELD_WIDTH}.{_DECIMALS}f}" for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    arr = np.asarray(A, dtype=float)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    return int(np.linalg.matrix_rank(arr))
