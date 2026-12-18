"""Decomposition service: algorithm registry and execution."""

from typing import Dict, List, Tuple

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.auxiliary import rank_of_matrix


class DecompositionAlgorithm:
    """A registered decomposition algorithm."""

    def __init__(self, name, code, func, labels):
        self.name = name
        self.code = code
        self.func = func
        self.labels = tuple(labels)

    def decompose(self, A):
        """Return a list of (label, matrix) pairs for input matrix A."""
        outputs = self.func(A)
        if len(outputs) != len(self.labels):
            raise RuntimeError(f"{self.code} returned unexpected output count")
        return [(label, np.asarray(M, dtype=float)) for label, M in zip(self.labels, outputs)]


class DecompositionResult:
    """Result of running one algorithm on one matrix."""

    def __init__(self, algorithmName, rank, matrices):
        self.algorithmName = algorithmName
        self.rank = rank
        self.matrices = matrices  # list of (label, numpy.ndarray)


class DecompositionService:
    """Registry of decomposition algorithms and dispatcher."""

    def __init__(self):
        self._algorithms: Dict[str, DecompositionAlgorithm] = {}
        self.register(DecompositionAlgorithm(
            "LU decomposition", "LU",
            lambda A: LU_factorization(A), ("L", "U", "P")))
        self.register(DecompositionAlgorithm(
            "QR decomposition (Gram-Schmidt)", "QR",
            lambda A: gram_schmidt(A), ("Q", "R")))
        self.register(DecompositionAlgorithm(
            "Householder orthogonal reduction", "HR",
            lambda A: householder_reflection(A), ("Q", "R")))
        self.register(DecompositionAlgorithm(
            "Givens orthogonal reduction", "GR",
            lambda A: givens_rotation(A), ("Q", "R")))
        self.register(DecompositionAlgorithm(
            "URV decomposition", "URV",
            lambda A: URV_factorization(A), ("U", "R", "V")))

    def register(self, algorithm):
        """Register a new algorithm under its code."""
        code = algorithm.code.upper()
        if code in self._algorithms:
            raise ValueError(f"algorithm '{code}' is already registered")
        self._algorithms[code] = algorithm

    @property
    def registeredAlgorithmCount(self) -> int:
        return len(self._algorithms)

    def codes(self) -> List[str]:
        return list(self._algorithms.keys())

    def run(self, code, A) -> DecompositionResult:
        """Run the algorithm identified by code on matrix A."""
        key = str(code).upper()
        if key not in self._algorithms:
            raise ValueError(f"unknown algorithm '{code}'")
        M = np.asarray(A, dtype=float)
        if M.ndim != 2:
            raise ValueError("input must be a 2-D matrix")
        algorithm = self._algorithms[key]
        rank = rank_of_matrix(M)
        matrices = algorithm.decompose(M)
        return DecompositionResult(algorithm.name, rank, matrices)
