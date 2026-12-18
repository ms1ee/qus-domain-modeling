"""Decomposition service: dispatches algorithm codes to implementations."""

from dataclasses import dataclass, field

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.auxiliary import rank_of_matrix


@dataclass
class DecompositionAlgorithm:
    code: str
    name: str
    factor_names: tuple
    function: object


@dataclass
class DecompositionResult:
    algorithm_code: str
    rank: int
    factors: list = field(default_factory=list)  # list of (name, numpy.ndarray)


def _lu(A):
    L, U, P = LU_factorization(A)
    return [("L", L), ("U", U), ("P", P)]


def _qr(A):
    Q, R = gram_schmidt(A)
    return [("Q", Q), ("R", R)]


def _hr(A):
    Q, R = householder_reflection(A)
    return [("Q", Q), ("R", R)]


def _gr(A):
    Q, R = givens_rotation(A)
    return [("Q", Q), ("R", R)]


def _urv(A):
    U, R, V = URV_factorization(A)
    return [("U", U), ("R", R), ("V", V)]


class DecompositionService:
    """Offers the registered decomposition algorithms and runs them."""

    def __init__(self):
        self._algorithms = {}
        self.register(DecompositionAlgorithm("LU", "LU decomposition", ("L", "U", "P"), _lu))
        self.register(DecompositionAlgorithm("QR", "QR decomposition (Gram-Schmidt)", ("Q", "R"), _qr))
        self.register(DecompositionAlgorithm("HR", "Householder orthogonal reduction", ("Q", "R"), _hr))
        self.register(DecompositionAlgorithm("GR", "Givens orthogonal reduction", ("Q", "R"), _gr))
        self.register(DecompositionAlgorithm("URV", "URV decomposition", ("U", "R", "V"), _urv))

    def register(self, algorithm):
        """Register a new algorithm without changing existing interfaces."""
        self._algorithms[algorithm.code.upper()] = algorithm

    @property
    def supportedAlgorithmCodes(self):
        return list(self._algorithms.keys())

    @property
    def supported_algorithm_codes(self):
        return list(self._algorithms.keys())

    def get_algorithm(self, code):
        key = str(code).upper()
        if key not in self._algorithms:
            raise ValueError(
                "Unknown algorithm '%s'. Supported: %s"
                % (code, ", ".join(self.supported_algorithm_codes))
            )
        return self._algorithms[key]

    def decompose(self, code, A):
        """Run the algorithm identified by code on matrix A."""
        algorithm = self.get_algorithm(code)
        A = np.array(A, dtype=float)
        factors = algorithm.function(A)
        rank = rank_of_matrix(A)
        return DecompositionResult(algorithm_code=algorithm.code, rank=rank, factors=factors)
