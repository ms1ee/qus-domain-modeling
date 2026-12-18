"""Decomposition service: registry of algorithms and result verification."""
from dataclasses import dataclass
from typing import Callable, Dict, List, Tuple

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization


class UnknownAlgorithmError(ValueError):
    """Raised when an unregistered algorithm code is requested."""


def _residual_lu(A, factors):
    L, U, P = factors
    return P @ A - L @ U


def _residual_qr(A, factors):
    Q, R = factors
    return Q @ R - A


def _residual_urv(A, factors):
    U, R, V = factors
    return U @ R @ V.T - A


@dataclass(frozen=True)
class DecompositionAlgorithm:
    """Describes one matrix decomposition algorithm."""
    code: str
    fullName: str
    factorNames: Tuple[str, ...]
    decomposeFunction: Callable
    residualFunction: Callable

    def decompose(self, A: np.ndarray) -> Tuple[np.ndarray, ...]:
        return tuple(self.decomposeFunction(A))

    def residual(self, A: np.ndarray, factors) -> np.ndarray:
        return self.residualFunction(A, factors)


@dataclass
class DecompositionResult:
    """Outcome of running one decomposition algorithm."""
    algorithmCode: str
    algorithmName: str
    factorNames: Tuple[str, ...]
    factors: Tuple[np.ndarray, ...]
    residual: float
    isVerified: bool

    def factor_items(self):
        return list(zip(self.factorNames, self.factors))


class DecompositionService:
    """Provides the registered decomposition algorithms.

    New algorithms can be added with register() without changing
    the existing invocation interface.
    """
    serviceName = "Matrix Decomposition Service"
    VERIFY_TOLERANCE = 1e-8

    def __init__(self):
        self._algorithms: Dict[str, DecompositionAlgorithm] = {}
        self.register(DecompositionAlgorithm(
            code="LU",
            fullName="LU decomposition with partial pivoting",
            factorNames=("P", "L", "U"),
            decomposeFunction=LU_factorization,
            residualFunction=_residual_lu,
        ))
        self.register(DecompositionAlgorithm(
            code="QR",
            fullName="QR decomposition based on Gram-Schmidt",
            factorNames=("Q", "R"),
            decomposeFunction=gram_schmidt,
            residualFunction=_residual_qr,
        ))
        self.register(DecompositionAlgorithm(
            code="HR",
            fullName="Orthogonal reduction based on Householder reduction",
            factorNames=("Q", "R"),
            decomposeFunction=householder_reflection,
            residualFunction=_residual_qr,
        ))
        self.register(DecompositionAlgorithm(
            code="GR",
            fullName="Orthogonal reduction based on Givens reduction",
            factorNames=("Q", "R"),
            decomposeFunction=givens_rotation,
            residualFunction=_residual_qr,
        ))
        self.register(DecompositionAlgorithm(
            code="URV",
            fullName="URV decomposition",
            factorNames=("U", "R", "V"),
            decomposeFunction=URV_factorization,
            residualFunction=_residual_urv,
        ))

    def register(self, algorithm: DecompositionAlgorithm) -> None:
        self._algorithms[algorithm.code.upper()] = algorithm

    def algorithmCodes(self) -> List[str]:
        return list(self._algorithms.keys())

    def get(self, code: str) -> DecompositionAlgorithm:
        key = str(code).upper()
        if key not in self._algorithms:
            raise UnknownAlgorithmError(
                f"unknown algorithm '{code}'; supported: {', '.join(self._algorithms)}")
        return self._algorithms[key]

    def decompose(self, code: str, A) -> DecompositionResult:
        algorithm = self.get(code)
        matrix = np.asarray(A, dtype=float)
        factors = algorithm.decompose(matrix)
        residual_matrix = algorithm.residual(matrix, factors)
        residual = float(np.max(np.abs(residual_matrix))) if residual_matrix.size else 0.0
        scale = max(1.0, float(np.linalg.norm(matrix)))
        verified = residual <= self.VERIFY_TOLERANCE * scale
        return DecompositionResult(
            algorithmCode=algorithm.code,
            algorithmName=algorithm.fullName,
            factorNames=algorithm.factorNames,
            factors=factors,
            residual=residual,
            isVerified=bool(verified),
        )
