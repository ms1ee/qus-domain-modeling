"""Auxiliary computations: formatted output and matrix rank."""
import numpy as np

PRINT_PRECISION = 6


def print_array(A):
    """Print only the values of A to stdout, one row per line."""
    arr = np.asarray(A, dtype=float)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    width = PRINT_PRECISION + 7
    for row in arr:
        print("  ".join(f"{value: {width}.{PRINT_PRECISION}f}" for value in row))


def rank_of_matrix(A):
    """Return the numerical rank of A as an int."""
    arr = np.asarray(A, dtype=float)
    if arr.size == 0:
        return 0
    return int(np.linalg.matrix_rank(arr))
