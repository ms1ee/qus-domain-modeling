"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np

PRECISION = 6


def print_array(A):
    """Print only the values of A to stdout, one matrix row per line.

    Values are formatted with a fixed number of decimal places and
    right-aligned in columns. A 1-D array is printed as a single row.
    """
    arr = np.asarray(A, dtype=float)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    if arr.ndim != 2:
        raise ValueError("only one- or two-dimensional arrays can be printed")
    if arr.size == 0:
        return

    width = PRECISION + 8
    for row in arr:
        cells = []
        for x in row:
            value = float(x)
            if abs(value) < 0.5 * 10 ** (-PRECISION):
                value = 0.0  # avoid printing negative zero
            cells.append(f"{value:>{width}.{PRECISION}f}")
        print("".join(cells))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A."""
    arr = np.asarray(A, dtype=float)
    if arr.size == 0:
        return 0
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    return int(np.linalg.matrix_rank(arr))
