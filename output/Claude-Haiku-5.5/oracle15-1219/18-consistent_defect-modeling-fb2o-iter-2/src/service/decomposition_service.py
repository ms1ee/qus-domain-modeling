"""Decomposition service: dispatches matrices to the registered algorithms."""
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Tuple

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization


@dataclass
class DecompositionAlgorithm:
    code: str
    name: str
    function: Callable
    factor_labels: Tuple[str, ...]


@dataclass
class DecompositionResult:
    algorithm_code: str
    algorithm_name: str
    factors: List[Tuple[str, np.ndarray]] = field(default_factory=list)

    @property
    def factorCount(self) -> int:
        return len(self.factors)

    @property
    def factor_count(self) -> int:
        return len(self.factors)


_ALGORITHMS: Dict[str, DecompositionAlgorithm] = {}


def register_algorithm(algorithm: DecompositionAlgorithm):
    """Register a decomposition algorithm; existing invocation interfaces are unaffected."""
    _ALGORITHMS[algorithm.code.upper()] = algorithm


register_algorithm(DecompositionAlgorithm(
    "LU", "LU decomposition", LU_factorization, ("L", "U", "P")))
register_algorithm(DecompositionAlgorithm(
    "QR", "QR decomposition based on Gram-Schmidt", gram_schmidt, ("Q", "R")))
register_algorithm(DecompositionAlgorithm(
    "HR", "Orthogonal reduction based on Householder Reduction", householder_reflection, ("Q", "R")))
register_algorithm(DecompositionAlgorithm(
    "GR", "Orthogonal reduction based on Givens Reduction", givens_rotation, ("Q", "R")))
register_algorithm(DecompositionAlgorithm(
    "URV", "URV decomposition", URV_factorization, ("U", "R", "V")))

SUPPORTED_ALGORITHMS: List[str] = list(_ALGORITHMS.keys())


class DecompositionService:
    """Provides the matrix decomposition computation service."""

    def __init__(self):
        self.supportedAlgorithms = list(SUPPORTED_ALGORITHMS)

    def get_algorithm(self, code: str) -> DecompositionAlgorithm:
        key = str(code).upper()
        if key not in _ALGORITHMS:
            raise ValueError(f"Unsupported algorithm '{code}'. "
                             f"Supported: {', '.join(SUPPORTED_ALGORITHMS)}.")
        return _ALGORITHMS[key]

    def decompose(self, code: str, A) -> DecompositionResult:
        algorithm = self.get_algorithm(code)
        outputs = algorithm.function(A)
        factors = [(label, np.asarray(mat, dtype=float))
                   for label, mat in zip(algorithm.factor_labels, outputs)]
        return DecompositionResult(algorithm.code, algorithm.name, factors)
