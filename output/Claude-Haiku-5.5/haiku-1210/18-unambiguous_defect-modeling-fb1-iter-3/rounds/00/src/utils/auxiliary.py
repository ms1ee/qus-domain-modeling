"""Auxiliary computations: formatted output and matrix rank."""

import numpy as np

DECIMAL_PRECISION = 4
_FIELD_WIDTH = 12


def _format_value(value, precision):
    if round(value, precision) == 0:
        value = 0.0  # avoid printing negative zero
    return f"{value:{_FIELD_WIDTH}.{precision}f}"


def format_array(A, precision=DECIMAL_PRECISION):
    """Return the values of A as a formatted string (values only)."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    lines = []
    for row in A:
        lines.append("".join(_format_value(float(v), precision) for v in row))
    return "\n".join(lines)


def print_array(A):
    """Print only the values of A to stdout with fixed decimal precision."""
    print(format_array(A))


def rank_of_matrix(A):
    """Return the numerical rank of A as an int."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    return int(np.linalg.matrix_rank(A))


class MatrixFormatter:
    """Formats matrices with a configurable decimal precision."""

    def __init__(self, decimal_precision=DECIMAL_PRECISION):
        self.decimal_precision = decimal_precision

    def format(self, A):
        return format_array(A, self.decimal_precision)

    def print(self, A):
        print(self.format(A))


class RankCalculator:
    """Computes matrix rank with a numerical tolerance."""

    def __init__(self, tolerance=None):
        self.tolerance = tolerance

    def rank(self, A):
        if self.tolerance is None:
            return rank_of_matrix(A)
        A = np.atleast_2d(np.asarray(A, dtype=float))
        singular_values = np.linalg.svd(A, compute_uv=False)
        return int(np.sum(singular_values > self.tolerance))
