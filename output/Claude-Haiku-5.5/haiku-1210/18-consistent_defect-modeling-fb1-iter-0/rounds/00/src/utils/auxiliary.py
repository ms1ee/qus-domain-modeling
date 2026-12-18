"""Auxiliary functions: matrix printing and rank calculation."""

import numpy as np

DECIMAL_PRECISION = 6


def _format_value(value):
    text = f"{float(value):.{DECIMAL_PRECISION}f}"
    if text.startswith("-") and float(text) == 0.0:
        text = text[1:]
    return text


def print_array(A):
    """Print only the values of A to stdout, with consistent decimal precision."""
    arr = np.atleast_2d(np.asarray(A, dtype=float))
    for row in arr:
        print("  ".join(_format_value(v) for v in row))


def rank_of_matrix(A) -> int:
    """Return the numerical rank of A."""
    arr = np.atleast_2d(np.asarray(A, dtype=float))
    if arr.size == 0:
        return 0
    return int(np.linalg.matrix_rank(arr))
