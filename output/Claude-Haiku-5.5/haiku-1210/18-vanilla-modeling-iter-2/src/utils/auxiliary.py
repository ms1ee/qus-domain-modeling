"""Auxiliary computations: matrix formatting and rank calculation."""
import numpy as np

DECIMAL_PRECISION = 4


class MatrixFormatter:
    """Formats matrices with a consistent number of decimal places."""

    def __init__(self, decimalPrecision: int = DECIMAL_PRECISION):
        self.decimalPrecision = decimalPrecision

    def format_array(self, A) -> str:
        M = np.atleast_2d(np.asarray(A, dtype=float))
        p = self.decimalPrecision
        cells = []
        for row in M:
            cells.append([f"{(0.0 if v == 0 else float(v)):.{p}f}" for v in row])
        width = max(len(c) for row in cells for c in row) if cells else 0
        lines = ["  ".join(c.rjust(width) for c in row) for row in cells]
        return "\n".join(lines)


class RankCalculator:
    """Computes matrix rank with an optional tolerance."""

    def __init__(self, tolerance=None):
        self.tolerance = tolerance

    def rank(self, A) -> int:
        M = np.atleast_2d(np.asarray(A, dtype=float))
        return int(np.linalg.matrix_rank(M, tol=self.tolerance))


def print_array(A):
    """Prints only the values of A to stdout with consistent decimal precision."""
    print(MatrixFormatter().format_array(A))


def rank_of_matrix(A) -> int:
    """Returns the rank of matrix A."""
    return RankCalculator().rank(A)
