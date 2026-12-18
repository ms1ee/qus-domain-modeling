"""Auxiliary matrix utilities: formatted output and rank computation."""

import numpy as np

PRINT_PRECISION = 6


def print_array(A):
    """Print only the values of matrix A to stdout, with fixed precision."""
    arr = np.asarray(A, dtype=float)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    # Suppress tiny values and negative zero for cleaner output.
    arr = np.where(np.abs(arr) < 0.5 * 10 ** (-PRINT_PRECISION), 0.0, arr) + 0.0
    width = PRINT_PRECISION + 7
    for row in arr:
        print("  ".join(f"{value:{width}.{PRINT_PRECISION}f}" for value in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    arr = np.asarray(A, dtype=float)
    if arr.size == 0:
        return 0
    return int(np.linalg.matrix_rank(arr))
