"""Decomposition service: algorithm registry and dispatch."""

from dataclasses import dataclass, field
from typing import Callable, Dict, List

import numpy as np

from model.Gram_Schmidt import gram_schmidt
from model.Givens import givens_rotation
from model.HouseHold import householder_reflection
from model.LU import LU_factorization
from model.URV import URV_factorization


@dataclass
class DecompositionAlgorithm:
    """Describes one decomposition algorithm."""
    name: str
    function: Callable
    factor_names: List[str] = field(default_factory=list)
    description: str = ""


@dataclass
class DecompositionResult:
    """Result of running a decomposition algorithm."""
    algorithm_name: str
    factor_names: List[str]
    factors: List[np.ndarray]


class DecompositionService:
    """Dispatches decomposition requests to registered algorithms."""

    def __init__(self):
        self._algorithms: Dict[str, DecompositionAlgorithm] = {}
        self.register(DecompositionAlgorithm(
            "LU", LU_factorization, ["L", "U", "P"], "LU decomposition with partial pivoting"))
        self.register(DecompositionAlgorithm(
            "QR", gram_schmidt, ["Q", "R"], "QR decomposition based on Gram-Schmidt"))
        self.register(DecompositionAlgorithm(
            "HR", householder_reflection, ["Q", "R"], "Orthogonal reduction based on Householder reflections"))
        self.register(DecompositionAlgorithm(
            "GR", givens_rotation, ["Q", "R"], "Orthogonal reduction based on Givens rotations"))
        self.register(DecompositionAlgorithm(
            "URV", URV_factorization, ["U", "R", "V"], "URV decomposition"))

    @property
    def supported_algorithms(self) -> List[str]:
        return list(self._algorithms.keys())

    def register(self, algorithm: DecompositionAlgorithm):
        """Register a new algorithm (does not affect existing ones)."""
        key = algorithm.name.upper()
        self._algorithms[key] = algorithm

    def get_algorithm(self, name: str) -> DecompositionAlgorithm:
        key = str(name).upper()
        if key not in self._algorithms:
            raise ValueError(
                f"Unsupported algorithm '{name}'. Supported: {', '.join(self.supported_algorithms)}.")
        return self._algorithms[key]

    def decompose(self, name: str, A) -> DecompositionResult:
        """Run the named algorithm on matrix A."""
        algorithm = self.get_algorithm(name)
        outputs = algorithm.function(np.array(A, dtype=float))
        if not isinstance(outputs, tuple):
            outputs = (outputs,)
        factors = [np.asarray(f, dtype=float) for f in outputs]
        return DecompositionResult(
            algorithm_name=algorithm.name,
            factor_names=list(algorithm.factor_names),
            factors=factors,
        )
