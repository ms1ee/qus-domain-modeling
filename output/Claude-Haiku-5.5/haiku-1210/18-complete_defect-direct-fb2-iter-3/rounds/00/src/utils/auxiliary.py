"""Auxiliary helpers: formatted matrix output and rank computation."""

import numpy as np


def print_array(A):
    """Print only the values of matrix A to stdout, one row per line."""
    arr = np.asarray(A, dtype=float)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    for row in arr:
        cells = []
        for v in row:
            value = 0.0 if abs(v) < 5e-13 else float(v)
            cells.append(f"{value:12.6f}")
        print("  ".join(cells))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    arr = np.asarray(A, dtype=float)
    if arr.size == 0:
        return 0
    return int(np.linalg.matrix_rank(arr))
