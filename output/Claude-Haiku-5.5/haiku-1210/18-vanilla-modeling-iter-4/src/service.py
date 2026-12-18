"""Decomposition service: algorithm registry and dispatch."""

from dataclasses import dataclass, field
from typing import Callable, Dict, List

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.auxiliary import rank_of_matrix


@dataclass
class DecompositionAlgorithm:
    """Describes a registered decomposition algorithm."""
    algorithmCode: str
    description: str
    function: Callable
    factorNames: List[str] = field(default_factory=list)


@dataclass
class DecompositionResult:
    """Result of running a decomposition."""
    algorithmCode: str
    computedRank: int
    isSuccessful: bool
    factors: Dict[str, np.ndarray] = field(default_factory=dict)
    errorMessage: str = ""


class DecompositionService:
    """Registers decomposition algorithms and runs them on matrices."""

    def __init__(self):
        self.serviceName = "MatrixDecompositionService"
        self._algorithms: Dict[str, DecompositionAlgorithm] = {}
        self._register_defaults()

    def register(self, algorithm: DecompositionAlgorithm) -> None:
        """Register a new algorithm under its code (case-insensitive)."""
        self._algorithms[algorithm.algorithmCode.upper()] = algorithm

    def _register_defaults(self) -> None:
        self.register(DecompositionAlgorithm(
            "LU", "LU decomposition with partial pivoting (P A = L U)",
            LU_factorization, ["L", "U", "P"]))
        self.register(DecompositionAlgorithm(
            "QR", "QR decomposition based on Gram-Schmidt (A = Q R)",
            gram_schmidt, ["Q", "R"]))
        self.register(DecompositionAlgorithm(
            "HR", "Orthogonal reduction based on Householder reflections (A = Q R)",
            householder_reflection, ["Q", "R"]))
        self.register(DecompositionAlgorithm(
            "GR", "Orthogonal reduction based on Givens rotations (A = Q R)",
            givens_rotation, ["Q", "R"]))
        self.register(DecompositionAlgorithm(
            "URV", "URV decomposition (A = U R V^T)",
            URV_factorization, ["U", "R", "V"]))

    def supported_codes(self) -> List[str]:
        return list(self._algorithms.keys())

    def get_algorithm(self, code: str) -> DecompositionAlgorithm:
        key = (code or "").upper()
        if key not in self._algorithms:
            raise ValueError(
                f"Unknown algorithm '{code}'. Supported: {', '.join(self.supported_codes())}."
            )
        return self._algorithms[key]

    def run(self, code: str, A) -> DecompositionResult:
        """Run the algorithm identified by code on matrix A."""
        algorithm = self.get_algorithm(code)
        matrix = np.asarray(A, dtype=float)
        try:
            outputs = algorithm.function(matrix)
        except ValueError as exc:
            return DecompositionResult(algorithm.algorithmCode, 0, False, {}, str(exc))
        except np.linalg.LinAlgError as exc:
            return DecompositionResult(algorithm.algorithmCode, 0, False, {}, str(exc))

        factors = {name: np.asarray(value) for name, value in zip(algorithm.factorNames, outputs)}
        rank = rank_of_matrix(matrix)
        return DecompositionResult(algorithm.algorithmCode, rank, True, factors, "")
