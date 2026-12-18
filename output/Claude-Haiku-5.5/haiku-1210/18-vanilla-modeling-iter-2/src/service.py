"""Decomposition service: algorithm registry and result container."""
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization


@dataclass(frozen=True)
class DecompositionAlgorithm:
    """Describes one decomposition method and how to run it."""
    code: str
    fullName: str
    factor_names: Tuple[str, ...]
    function: Callable[[np.ndarray], tuple]

    def decompose(self, A: np.ndarray) -> tuple:
        return self.function(A)


class DecompositionResult:
    """Outcome of running a decomposition algorithm."""

    def __init__(self, decompositionType: str, isSuccessful: bool,
                 factors: Optional[List[Tuple[str, np.ndarray]]] = None, message: str = ""):
        self.decompositionType = decompositionType
        self.isSuccessful = isSuccessful
        self.factors = factors or []
        self.message = message


class DecompositionService:
    """Provides the registered decomposition algorithms."""

    serviceName = "Matrix Decomposition Service"

    def __init__(self):
        self._algorithms: Dict[str, DecompositionAlgorithm] = {}
        self.register(DecompositionAlgorithm(
            "LU", "LU decomposition with partial pivoting", ("L", "U", "P"), LU_factorization))
        self.register(DecompositionAlgorithm(
            "QR", "QR decomposition based on Gram-Schmidt", ("Q", "R"), gram_schmidt))
        self.register(DecompositionAlgorithm(
            "HR", "Orthogonal reduction based on Householder Reduction", ("Q", "R"),
            householder_reflection))
        self.register(DecompositionAlgorithm(
            "GR", "Orthogonal reduction based on Givens Reduction", ("Q", "R"), givens_rotation))
        self.register(DecompositionAlgorithm(
            "URV", "URV decomposition", ("U", "R", "V"), URV_factorization))

    def register(self, algorithm: DecompositionAlgorithm) -> None:
        """Adds an algorithm; existing invocation interfaces are unaffected."""
        self._algorithms[algorithm.code.upper()] = algorithm

    def supported_codes(self) -> List[str]:
        return list(self._algorithms.keys())

    def get_algorithm(self, code: str) -> Optional[DecompositionAlgorithm]:
        return self._algorithms.get(str(code).upper())

    def run(self, code: str, A: np.ndarray) -> DecompositionResult:
        algorithm = self.get_algorithm(code)
        if algorithm is None:
            return DecompositionResult(str(code), False,
                                       message=f"unsupported algorithm '{code}'")
        try:
            outputs = algorithm.decompose(A)
        except (ValueError, np.linalg.LinAlgError) as exc:
            return DecompositionResult(algorithm.code, False, message=str(exc))
        factors = [(name, np.asarray(matrix, dtype=float))
                   for name, matrix in zip(algorithm.factor_names, outputs)]
        return DecompositionResult(algorithm.code, True, factors=factors)
