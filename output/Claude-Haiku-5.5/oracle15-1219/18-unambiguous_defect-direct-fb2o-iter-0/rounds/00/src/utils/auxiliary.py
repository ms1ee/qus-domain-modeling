"""Auxiliary helpers: formatted output and rank computation."""

import numpy as np

PRINT_PRECISION = 4


def print_array(A):
    """Print only the values of matrix A to stdout, formatted with fixed decimals."""
    arr = np.asarray(A, dtype=float)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    if arr.ndim != 2:
        raise ValueError("print_array expects a 1-D or 2-D array")

    # Avoid printing negative zero artifacts.
    arr = np.where(np.abs(arr) < 0.5 * 10 ** (-PRINT_PRECISION), 0.0, arr)
    width = PRINT_PRECISION + 6
    for row in arr:
        print("  ".join(f"{v:{width}.{PRINT_PRECISION}f}" for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A."""
    arr = np.asarray(A, dtype=float)
    if arr.size == 0:
        return 0
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    return int(np.linalg.matrix_rank(arr))
