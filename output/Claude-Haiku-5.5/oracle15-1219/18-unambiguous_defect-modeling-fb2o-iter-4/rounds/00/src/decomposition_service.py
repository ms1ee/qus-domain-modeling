"""Decomposition service: algorithm registry and dispatch."""

from dataclasses import dataclass, field

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.auxiliary import rank_of_matrix
from data_manager import DataManager


class UnsupportedAlgorithmError(ValueError):
    """Raised when an unknown algorithm name is requested."""


@dataclass
class DecompositionResult:
    algorithmName: str
    factors: list = field(default_factory=list)
    rank: int = 0
    factorNames: list = field(default_factory=list)


class DecompositionAlgorithm:
    """Base class for decomposition algorithms.

    Subclasses set `name`, `description`, `factorNames` and implement
    `factorize(A)` returning a tuple of numpy arrays matching `factorNames`.
    """

    name = ""
    description = ""
    factorNames = ()

    def factorize(self, A):
        raise NotImplementedError

    def decompose(self, A):
        A = np.asarray(A, dtype=float)
        factors = tuple(self.factorize(A))
        return DecompositionResult(
            algorithmName=self.name,
            factors=list(factors),
            rank=rank_of_matrix(A),
            factorNames=list(self.factorNames),
        )


class LUDecomposition(DecompositionAlgorithm):
    name = "LU"
    description = "LU decomposition with partial pivoting (P @ A = L @ U)"
    factorNames = ("L", "U", "P")

    def factorize(self, A):
        return LU_factorization(A)


class QRDecomposition(DecompositionAlgorithm):
    name = "QR"
    description = "QR decomposition based on Gram-Schmidt (A = Q @ R)"
    factorNames = ("Q", "R")

    def factorize(self, A):
        return gram_schmidt(A)


class HRDecomposition(DecompositionAlgorithm):
    name = "HR"
    description = "Orthogonal reduction based on Householder reflections (A = Q @ R)"
    factorNames = ("Q", "R")

    def factorize(self, A):
        return householder_reflection(A)


class GRDecomposition(DecompositionAlgorithm):
    name = "GR"
    description = "Orthogonal reduction based on Givens rotations (A = Q @ R)"
    factorNames = ("Q", "R")

    def factorize(self, A):
        return givens_rotation(A)


class URVDecomposition(DecompositionAlgorithm):
    name = "URV"
    description = "URV decomposition (A = U @ R @ V.T)"
    factorNames = ("U", "R", "V")

    def factorize(self, A):
        return URV_factorization(A)


class DecompositionService:
    """Dispatches decomposition requests to registered algorithms."""

    def __init__(self, data_manager=None):
        self.data_manager = data_manager if data_manager is not None else DataManager()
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
        """Register an algorithm; existing invocation interfaces are unaffected."""
        self._algorithms[algorithm.name.upper()] = algorithm

    @property
    def supportedAlgorithmNames(self):
        return list(self._algorithms.keys())

    def get_algorithm(self, modelName):
        key = str(modelName).strip().upper()
        if key not in self._algorithms:
            raise UnsupportedAlgorithmError(
                f"unsupported algorithm '{modelName}'. Supported: "
                + ", ".join(self.supportedAlgorithmNames)
            )
        return self._algorithms[key]

    def decompose(self, modelName, matrix):
        return self.get_algorithm(modelName).decompose(matrix)

    def run(self, modelName, input_path=None):
        model = str(modelName).strip().upper()
        algorithm = self.get_algorithm(model)
        path = self.data_manager.resolve_path(input_path)
        matrix = self.data_manager.load_matrix(path, model)
        return algorithm.decompose(matrix)
