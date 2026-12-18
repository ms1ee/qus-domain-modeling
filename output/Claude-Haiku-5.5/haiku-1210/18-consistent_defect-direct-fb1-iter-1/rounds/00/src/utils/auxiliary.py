"""Auxiliary matrix utilities: formatted output and rank computation."""

import numpy as np


def print_array(A):
    """Print only the values of A to stdout with consistent decimal precision."""
    arr = np.asarray(A, dtype=float)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    for row in arr:
        print(" ".join(f"{float(v):12.6f}" for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A as an int."""
    arr = np.asarray(A, dtype=float)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    return int(np.linalg.matrix_rank(arr))
