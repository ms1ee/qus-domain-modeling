"""Auxiliary computations: formatted output and rank calculation."""

from dataclasses import dataclass

import numpy as np

DEFAULT_DECIMAL_PRECISION = 6


class MatrixFormatter:
    """Formats matrices with a consistent number of decimal places."""

    def __init__(self, decimalPrecision=DEFAULT_DECIMAL_PRECISION):
        self.decimalPrecision = decimalPrecision

    def format(self, A):
        """Return the matrix values as a string, one row per line."""
        A = np.atleast_2d(np.asarray(A, dtype=float))
        lines = []
        for row in A:
            lines.append("  ".join(f"{value:.{self.decimalPrecision}f}" for value in row))
        return "\n".join(lines)


class RankCalculator:
    """Computes matrix rank with an optional tolerance."""

    def __init__(self, tolerance=None):
        self.tolerance = tolerance

    def rank(self, A):
        A = np.atleast_2d(np.asarray(A, dtype=float))
        if self.tolerance is None:
            return int(np.linalg.matrix_rank(A))
        return int(np.linalg.matrix_rank(A, tol=self.tolerance))


@dataclass
class RankResult:
    rank: int
    fullPrecisionOutput: str


_default_formatter = MatrixFormatter()


def format_array(A, precision=DEFAULT_DECIMAL_PRECISION):
    """Return the formatted values of A as a string."""
    return MatrixFormatter(precision).format(A)


def print_array(A):
    """Print only the values of A to stdout with consistent decimal precision."""
    print(_default_formatter.format(A))


def format_full_precision(A):
    """Return the values of A at full floating-point precision (repr)."""
    A = np.atleast_2d(np.asarray(A, dtype=float))
    lines = []
    for row in A:
        lines.append("  ".join(repr(float(value)) for value in row))
    return "\n".join(lines)


def rank_of_matrix(A):
    """Return the rank of matrix A as an int."""
    return RankCalculator().rank(A)


def compute_rank_result(A):
    """Return a RankResult with the rank and a full-precision matrix output."""
    return RankResult(rank=rank_of_matrix(A), fullPrecisionOutput=format_full_precision(A))
