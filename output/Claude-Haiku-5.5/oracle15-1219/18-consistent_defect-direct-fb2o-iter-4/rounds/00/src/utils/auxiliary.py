"""Auxiliary functions: matrix printing and rank computation."""

import numpy as np


def _as_2d(A):
    A = np.asarray(A, dtype=float)
    if A.ndim == 1:
        A = A.reshape(1, -1)
    return A


def print_array(A):
    """Print only the values of A, one row per line, with consistent 6-decimal precision."""
    A = _as_2d(A)
    for row in A:
        print("  ".join(f"{v:12.6f}" for v in row))


def print_array_full(A):
    """Print the values of A at full floating-point precision (shortest round-trip repr)."""
    A = _as_2d(A)
    for row in A:
        print("  ".join(repr(float(v)) for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of A as an int."""
    A = _as_2d(A)
    if A.size == 0:
        return 0
    return int(np.linalg.matrix_rank(A))
