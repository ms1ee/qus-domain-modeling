"""Algorithm registry and decomposition invocation service."""

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization


@dataclass(frozen=True)
class DecompositionAlgorithm:
    """A registered matrix decomposition algorithm."""

    code: str
    name: str
    description: str
    factor_labels: Tuple[str, ...]
    function: Callable[[np.ndarray], tuple]

    def decompose(self, A):
        return self.function(np.asarray(A, dtype=float))


@dataclass
class DecompositionResult:
    """Outcome of applying one algorithm to a matrix."""

    algorithm_code: str
    success: bool
    factors: List[Tuple[str, np.ndarray]] = field(default_factory=list)
    error_message: Optional[str] = None


class DecompositionService:
    """Holds the algorithm registry and runs decompositions."""

    def __init__(self):
        self._registry: Dict[str, DecompositionAlgorithm] = {}

    def register(self, algorithm: DecompositionAlgorithm):
        code = algorithm.code.upper()
        if code in self._registry:
            raise ValueError(f"algorithm '{code}' is already registered")
        self._registry[code] = algorithm

    def algorithm_codes(self) -> List[str]:
        return list(self._registry.keys())

    def has_algorithm(self, code: str) -> bool:
        return code.upper() in self._registry

    def get_algorithm(self, code: str) -> DecompositionAlgorithm:
        key = code.upper()
        if key not in self._registry:
            raise KeyError(f"unknown algorithm '{code}'")
        return self._registry[key]

    def decompose(self, code: str, A) -> DecompositionResult:
        algorithm = self.get_algorithm(code)
        try:
            outputs = algorithm.decompose(A)
        except (ValueError, np.linalg.LinAlgError) as exc:
            return DecompositionResult(algorithm.code, False, [], str(exc))
        factors = list(zip(algorithm.factor_labels, outputs))
        return DecompositionResult(algorithm.code, True, factors, None)

    def decompose_all(self, A) -> List[DecompositionResult]:
        return [self.decompose(code, A) for code in self.algorithm_codes()]


def create_default_service() -> DecompositionService:
    """Build a service with the five built-in algorithms registered."""
    service = DecompositionService()
    service.register(DecompositionAlgorithm(
        code="LU",
        name="LU decomposition",
        description="LU decomposition with partial pivoting (P @ A = L @ U)",
        factor_labels=("L", "U", "P"),
        function=LU_factorization,
    ))
    service.register(DecompositionAlgorithm(
        code="QR",
        name="QR decomposition (Gram-Schmidt)",
        description="QR decomposition based on the Gram-Schmidt process (A = Q @ R)",
        factor_labels=("Q", "R"),
        function=gram_schmidt,
    ))
    service.register(DecompositionAlgorithm(
        code="HR",
        name="Householder reduction",
        description="Orthogonal reduction based on Householder reflections (A = Q @ R)",
        factor_labels=("Q", "R"),
        function=householder_reflection,
    ))
    service.register(DecompositionAlgorithm(
        code="GR",
        name="Givens reduction",
        description="Orthogonal reduction based on Givens rotations (A = Q @ R)",
        factor_labels=("Q", "R"),
        function=givens_rotation,
    ))
    service.register(DecompositionAlgorithm(
        code="URV",
        name="URV decomposition",
        description="URV decomposition (A = U @ R @ V.T)",
        factor_labels=("U", "R", "V"),
        function=URV_factorization,
    ))
    return service
