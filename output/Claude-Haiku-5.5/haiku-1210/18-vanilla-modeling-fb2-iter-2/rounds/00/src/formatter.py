"""Formatted matrix output with consistent decimal precision."""

from utils.auxiliary import format_array, DEFAULT_PRECISION


class MatrixFormatter:
    def __init__(self, decimalPrecision=DEFAULT_PRECISION):
        self.decimalPrecision = decimalPrecision

    def format(self, A):
        return format_array(A, self.decimalPrecision)

    def show(self, A):
        print(self.format(A))
