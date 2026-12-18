import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.auxiliary import rank_of_matrix


class DecompositionResult:
    def __init__(self, algorithmName, factors):
        """factors: list of (label, numpy.ndarray) tuples."""
        self.algorithmName = algorithmName
        self.factors = list(factors)

    @property
    def factorCount(self):
        return len(self.factors)


class DecompositionAlgorithm:
    """Base class for decomposition algorithms. New algorithms subclass this and register."""

    def __init__(self, name, code):
        self.name = name
        self.code = code

    def decompose(self, A):
        raise NotImplementedError


class LUDecomposition(DecompositionAlgorithm):
    def __init__(self):
        super().__init__("LU", "model.LU")

    def decompose(self, A):
        L, U, P = LU_factorization(A)
        return DecompositionResult(self.name, [("L", L), ("U", U), ("P", P)])


class QRDecomposition(DecompositionAlgorithm):
    def __init__(self):
        super().__init__("QR", "model.Gram_Schmidt")

    def decompose(self, A):
        Q, R = gram_schmidt(A)
        return DecompositionResult(self.name, [("Q", Q), ("R", R)])


class HRDecomposition(DecompositionAlgorithm):
    def __init__(self):
        super().__init__("HR", "model.HouseHold")

    def decompose(self, A):
        Q, R = householder_reflection(A)
        return DecompositionResult(self.name, [("Q", Q), ("R", R)])


class GRDecomposition(DecompositionAlgorithm):
    def __init__(self):
        super().__init__("GR", "model.Givens")

    def decompose(self, A):
        Q, R = givens_rotation(A)
        return DecompositionResult(self.name, [("Q", Q), ("R", R)])


class URVDecomposition(DecompositionAlgorithm):
    def __init__(self):
        super().__init__("URV", "model.URV")

    def decompose(self, A):
        U, R, V = URV_factorization(A)
        return DecompositionResult(self.name, [("U", U), ("R", R), ("V", V)])


class DecompositionService:
    """Registers decomposition algorithms and dispatches decomposition requests."""

    def __init__(self):
        self._algorithms = {}
        for algorithm in (
            LUDecomposition(),
            QRDecomposition(),
            HRDecomposition(),
            GRDecomposition(),
            URVDecomposition(),
        ):
            self.register(algorithm)

    def register(self, algorithm):
        self._algorithms[algorithm.name.upper()] = algorithm

    @property
    def registeredAlgorithmNames(self):
        return list(self._algorithms.keys())

    def decompose(self, name, A):
        key = name.strip().upper()
        if key not in self._algorithms:
            raise ValueError(f"unknown algorithm '{name}'")
        matrix = np.asarray(A, dtype=float)
        return self._algorithms[key].decompose(matrix)

    def calculate_rank(self, A):
        return rank_of_matrix(A)
