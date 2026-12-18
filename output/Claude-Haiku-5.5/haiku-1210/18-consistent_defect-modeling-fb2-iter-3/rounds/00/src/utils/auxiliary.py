"""Auxiliary computations: matrix formatting and rank calculation."""
import numpy as np


DEFAULT_DECIMAL_PRECISION = 6
DEFAULT_RANK_TOLERANCE = 1e-10


class MatrixFormatter:
    """Formats matrices with a consistent number of decimal places."""

    def __init__(self, decimalPrecision=DEFAULT_DECIMAL_PRECISION):
        self.decimalPrecision = int(decimalPrecision)

    def format_matrix(self, A):
        """Return the matrix values as a string, one row per line, space-separated."""
        A = np.atleast_2d(np.asarray(A, dtype=float))
        fmt = f"{{:.{self.decimalPrecision}f}}"
        return "\n".join(" ".join(fmt.format(v) for v in row) for row in A)

    def print_matrix(self, A):
        print(self.format_matrix(A))


def print_array(A):
    """Print only the values of A to stdout with consistent decimal precision."""
    MatrixFormatter().print_matrix(A)


class RankCalculator:
    """Computes matrix rank using a numerical tolerance."""

    def __init__(self, tolerance=DEFAULT_RANK_TOLERANCE):
        self.tolerance = float(tolerance)

    def compute(self, A):
        A = np.atleast_2d(np.asarray(A, dtype=float))
        return int(np.linalg.matrix_rank(A, tol=self.tolerance))


def rank_of_matrix(A):
    """Return the rank of matrix A as an int."""
    return RankCalculator().compute(A)
