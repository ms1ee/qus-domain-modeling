"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np

DECIMAL_PRECISION = 4
_FIELD_WIDTH = 12


def _format_value(value):
    text = f"{value:.{DECIMAL_PRECISION}f}"
    if text.startswith("-") and float(text) == 0.0:
        text = text[1:]
    return f"{text:>{_FIELD_WIDTH}}"


def print_array(A):
    """Print only the values of A to stdout, with consistent decimal precision."""
    matrix = np.atleast_2d(np.asarray(A, dtype=float))
    for row in matrix:
        print(" ".join(_format_value(v) for v in row))


def rank_of_matrix(A):
    """Return the numerical rank of A."""
    matrix = np.atleast_2d(np.asarray(A, dtype=float))
    return int(np.linalg.matrix_rank(matrix))
