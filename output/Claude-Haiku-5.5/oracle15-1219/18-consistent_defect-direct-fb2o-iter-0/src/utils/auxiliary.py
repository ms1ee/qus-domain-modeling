"""Auxiliary matrix output and rank computation."""

import numpy as np


def print_array(A):
    """Print only the values of A to stdout with consistent decimal precision."""
    A = np.asarray(A, dtype=float)
    if A.ndim == 1:
        A = A.reshape(1, -1)
    for row in A:
        print(" ".join(f"{float(v) + 0.0:12.6f}" for v in row))


def print_array_full(A):
    """Print the values of A to stdout at full floating-point precision."""
    A = np.asarray(A, dtype=float)
    if A.ndim == 1:
        A = A.reshape(1, -1)
    for row in A:
        print(" ".join(repr(float(v) + 0.0) for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of A as an int."""
    A = np.asarray(A, dtype=float)
    return int(np.linalg.matrix_rank(A))
