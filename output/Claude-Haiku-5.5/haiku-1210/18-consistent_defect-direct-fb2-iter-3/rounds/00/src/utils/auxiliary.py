"""Auxiliary matrix utilities: formatted output and rank computation."""

import numpy as np


def print_array(A):
    """Print only the values of A to stdout with consistent decimal precision."""
    arr = np.atleast_2d(np.asarray(A, dtype=float))
    for row in arr:
        print("  ".join(f"{float(v):12.6f}" for v in row))


def print_array_full(A):
    """Print the values of A to stdout at full floating-point precision."""
    arr = np.atleast_2d(np.asarray(A, dtype=float))
    for row in arr:
        print("  ".join(repr(float(v)) for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A."""
    arr = np.atleast_2d(np.asarray(A, dtype=float))
    if arr.ndim != 2:
        raise ValueError("input must be a 2-D matrix")
    return int(np.linalg.matrix_rank(arr))
