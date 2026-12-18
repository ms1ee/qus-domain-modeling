"""Auxiliary computations: formatted output and matrix rank."""

import math

import numpy as np


class MatrixFormatter:
    """Formats matrices with a fixed number of decimal places."""

    def __init__(self, decimalPrecision=4):
        self.decimalPrecision = int(decimalPrecision)

    def format_lines(self, A):
        arr = np.asarray(A, dtype=float)
        if arr.ndim == 1:
            arr = arr.reshape(1, -1)
        p = self.decimalPrecision
        threshold = 0.5 * 10 ** (-p)

        cells = []
        for row in arr:
            cell_row = []
            for v in row:
                x = float(v)
                if math.isfinite(x) and abs(x) < threshold:
                    x = 0.0  # avoid printing "-0.0000"
                cell_row.append(f"{x:.{p}f}")
            cells.append(cell_row)

        width = max((len(c) for r in cells for c in r), default=0)
        return ["  ".join(c.rjust(width) for c in r) for r in cells]

    def format(self, A) -> str:
        return "\n".join(self.format_lines(A))


class RankCalculator:
    """Computes the numerical rank of a matrix via singular values."""

    def __init__(self, tolerance=None):
        self.tolerance = None if tolerance is None else float(tolerance)

    def rank(self, A) -> int:
        arr = np.asarray(A, dtype=float)
        if arr.ndim == 1:
            arr = arr.reshape(1, -1)
        if arr.size == 0:
            return 0
        s = np.linalg.svd(arr, compute_uv=False)
        if s.size == 0 or s[0] == 0.0:
            return 0
        if self.tolerance is None:
            tol = max(arr.shape) * np.finfo(float).eps * s[0]
        else:
            tol = self.tolerance
        return int(np.sum(s > tol))


def print_array(A):
    """Print only the values of A, with consistent decimal precision."""
    print(MatrixFormatter().format(A))


def rank_of_matrix(A) -> int:
    """Return the numerical rank of A."""
    return RankCalculator().rank(A)
