"""Decomposition service: algorithm registry and decomposition orchestration."""

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.auxiliary import rank_of_matrix


@dataclass(frozen=True)
class DecompositionAlgorithm:
    """A registered decomposition method."""
    code: str
    fullName: str
    function: Callable
    factorNames: tuple


@dataclass
class DecompositionResult:
    """Outcome of a decomposition: named factors and the rank of the input."""
    algorithmCode: str
    factors: Dict[str, np.ndarray] = field(default_factory=dict)
    rank: int = 0


class AlgorithmRegistry:
    """Holds the available decomposition algorithms keyed by code."""

    def __init__(self):
        self._algorithms: Dict[str, DecompositionAlgorithm] = {}

    @property
    def registeredCount(self) -> int:
        return len(self._algorithms)

    def register(self, algorithm: DecompositionAlgorithm) -> None:
        code = algorithm.code.upper()
        if code in self._algorithms:
            raise ValueError("algorithm already registered: %s" % code)
        self._algorithms[code] = algorithm

    def contains(self, code: str) -> bool:
        return code is not None and code.upper() in self._algorithms

    def get(self, code: str) -> DecompositionAlgorithm:
        if not self.contains(code):
            raise KeyError(code)
        return self._algorithms[code.upper()]

    def codes(self) -> List[str]:
        return list(self._algorithms.keys())


def create_default_registry() -> AlgorithmRegistry:
    registry = AlgorithmRegistry()
    registry.register(DecompositionAlgorithm(
        "LU", "LU decomposition (partial pivoting)",
        LU_factorization, ("L", "U", "P")))
    registry.register(DecompositionAlgorithm(
        "QR", "QR decomposition (Gram-Schmidt)",
        gram_schmidt, ("Q", "R")))
    registry.register(DecompositionAlgorithm(
        "HR", "Orthogonal reduction (Householder Reduction)",
        householder_reflection, ("Q", "R")))
    registry.register(DecompositionAlgorithm(
        "GR", "Orthogonal reduction (Givens Reduction)",
        givens_rotation, ("Q", "R")))
    registry.register(DecompositionAlgorithm(
        "URV", "URV decomposition",
        URV_factorization, ("U", "R", "V")))
    return registry


class DecompositionService:
    """Runs registered decomposition algorithms on matrices."""

    def __init__(self, registry: Optional[AlgorithmRegistry] = None):
        self.name = "DecompositionService"
        self.registry = registry if registry is not None else create_default_registry()

    def available_models(self) -> List[str]:
        return self.registry.codes()

    def decompose(self, model: str, A) -> DecompositionResult:
        algorithm = self.registry.get(model)
        matrix = np.asarray(A, dtype=float)
        outputs = algorithm.function(matrix)
        factors = dict(zip(algorithm.factorNames, outputs))
        return DecompositionResult(
            algorithmCode=algorithm.code,
            factors=factors,
            rank=rank_of_matrix(matrix),
        )
