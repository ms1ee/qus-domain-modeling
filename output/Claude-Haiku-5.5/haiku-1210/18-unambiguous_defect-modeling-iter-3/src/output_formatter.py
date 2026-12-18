"""Formatted output of decomposition results."""
from decomposition import DecompositionResult, get_algorithm
from utils.auxiliary import format_array


class OutputFormatter:
    def __init__(self, decimalPrecision: int = 4):
        self.decimalPrecision = decimalPrecision

    def print_result(self, result: DecompositionResult) -> None:
        algorithm = get_algorithm(result.algorithmCode)
        print(f"Decomposition: {algorithm.name} ({result.algorithmCode})")
        print(f"Matrix rank: {result.rank}")
        for label, matrix in result.factors:
            rows, cols = matrix.shape
            print(f"{label} ({rows}x{cols}):")
            print(format_array(matrix, self.decimalPrecision))
            print()
