"""Decomposition service: registry of algorithms and result packaging."""

from dataclasses import dataclass, field

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.auxiliary import rank_of_matrix


@dataclass
class DecompositionResult:
    """Result of running a decomposition algorithm on a matrix."""

    algorithmName: str
    rank: int
    factors: list = field(default_factory=list)  # list of (label, numpy.ndarray)


class DecompositionAlgorithm:
    """A named decomposition algorithm with its factor labels."""

    def __init__(self, name, code, labels):
        self.name = name
        self.code = code
        self.labels = tuple(labels)

    def run(self, A):
        outputs = self.code(A)
        return list(zip(self.labels, outputs))


class DecompositionService:
    """Dispatches decomposition requests to registered algorithms."""

    def __init__(self):
        self._algorithms = {}
        self.availableModels = []
        self.register(DecompositionAlgorithm("LU", LU_factorization, ("P", "L", "U")))
        self.register(DecompositionAlgorithm("QR", gram_schmidt, ("Q", "R")))
        self.register(DecompositionAlgorithm("HR", householder_reflection, ("Q", "R")))
        self.register(DecompositionAlgorithm("GR", givens_rotation, ("Q", "R")))
        self.register(DecompositionAlgorithm("URV", URV_factorization, ("U", "R", "V")))

    def register(self, algorithm):
        """Register a new algorithm without changing existing interfaces."""
        key = algorithm.name.upper()
        self._algorithms[key] = algorithm
        if key not in self.availableModels:
            self.availableModels.append(key)

    def decompose(self, model, A):
        """Run the algorithm named by model on matrix A and return a result."""
        key = str(model).upper()
        if key not in self._algorithms:
            raise ValueError(
                f"unknown model '{model}'; expected one of {', '.join(self.availableModels)}"
            )
        algorithm = self._algorithms[key]
        matrix = np.asarray(A, dtype=float)
        factors = algorithm.run(matrix)
        rank = rank_of_matrix(matrix)
        return DecompositionResult(algorithmName=key, rank=rank, factors=factors)
