"""Auxiliary helpers: formatted output and rank computation."""

import numpy as np

from config import DEFAULT_DECIMAL_PRECISION


def print_array(A):
    """Print only the values of matrix A to stdout, with fixed decimal precision."""
    arr = np.asarray(A, dtype=float)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    if arr.ndim != 2:
        raise ValueError("print_array expects a one- or two-dimensional array.")

    precision = DEFAULT_DECIMAL_PRECISION
    threshold = 0.5 * 10 ** (-precision)

    cells = []
    for row in arr:
        row_cells = []
        for v in row:
            value = 0.0 if abs(v) < threshold else float(v)
            row_cells.append(f"{value:.{precision}f}")
        cells.append(row_cells)

    width = max((len(c) for row in cells for c in row), default=0)
    for row_cells in cells:
        print("  ".join(c.rjust(width) for c in row_cells))


def rank_of_matrix(A):
    """Return the numerical rank of matrix A."""
    arr = np.asarray(A, dtype=float)
    if arr.size == 0:
        return 0
    return int(np.linalg.matrix_rank(arr))
