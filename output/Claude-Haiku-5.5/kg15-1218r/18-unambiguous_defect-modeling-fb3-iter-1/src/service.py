"""Decomposition service: algorithm registry, execution and verification."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, List, Tuple

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.auxiliary import rank_of_matrix

VERIFICATION_TOLERANCE = 1e-8


class DecompositionAlgorithm(ABC):
    """Base class for all decomposition algorithms."""

    factor_names: Tuple[str, ...] = ()

    def __init__(self, code: str, name: str):
        self.code = code
        self.name = name

    @abstractmethod
    def decompose(self, A) -> Tuple[np.ndarray, ...]:
        """Compute the factors of A."""

    @abstractmethod
    def reconstruct(self, factors) -> np.ndarray:
        """Rebuild the approximation of A from the factors."""

    def verify(self, A, factors) -> float:
        """Return the Frobenius norm of the reconstruction error."""
        reconstructed = self.reconstruct(factors)
        return float(np.linalg.norm(reconstructed - np.asarray(A, dtype=float)))


class LUDecomposition(DecompositionAlgorithm):
    factor_names = ("L", "U", "P")

    def __init__(self, pivoting: bool = True):
        super().__init__("LU", "LU decomposition")
        self.pivoting = pivoting  # partial pivoting is always applied

    def decompose(self, A):
        return LU_factorization(A)

    def reconstruct(self, factors):
        L, U, P = factors
        return P.T @ L @ U


class QRDecomposition(DecompositionAlgorithm):
    factor_names = ("Q", "R")

    def __init__(self, method: str = "Gram-Schmidt"):
        super().__init__("QR", "QR decomposition (Gram-Schmidt)")
        self.method = method

    def decompose(self, A):
        return gram_schmidt(A)

    def reconstruct(self, factors):
        Q, R = factors
        return Q @ R


class HRDecomposition(DecompositionAlgorithm):
    factor_names = ("Q", "R")

    def __init__(self, method: str = "Householder"):
        super().__init__("HR", "Orthogonal reduction (Householder)")
        self.method = method

    def decompose(self, A):
        return householder_reflection(A)

    def reconstruct(self, factors):
        Q, R = factors
        return Q @ R


class GRDecomposition(DecompositionAlgorithm):
    factor_names = ("Q", "R")

    def __init__(self, method: str = "Givens"):
        super().__init__("GR", "Orthogonal reduction (Givens)")
        self.method = method

    def decompose(self, A):
        return givens_rotation(A)

    def reconstruct(self, factors):
        Q, R = factors
        return Q @ R


class URVDecomposition(DecompositionAlgorithm):
    factor_names = ("U", "R", "V")

    def __init__(self, method: str = "URV"):
        super().__init__("URV", "URV decomposition")
        self.method = method

    def decompose(self, A):
        return URV_factorization(A)

    def reconstruct(self, factors):
        U, R, V = factors
        return U @ R @ V.T


@dataclass
class DecompositionResult:
    algorithmCode: str
    isValid: bool
    verificationError: float
    factors: Tuple[np.ndarray, ...] = field(default_factory=tuple)


class DecompositionService:
    """Registry and executor for decomposition algorithms."""

    def __init__(self):
        self.registeredAlgorithms: Dict[str, DecompositionAlgorithm] = {}
        for algorithm in (
            LUDecomposition(),
            QRDecomposition(),
            HRDecomposition(),
            GRDecomposition(),
            URVDecomposition(),
        ):
            self.register(algorithm)

    def register(self, algorithm: DecompositionAlgorithm) -> None:
        code = algorithm.code.upper()
        if code in self.registeredAlgorithms:
            raise ValueError(f"Algorithm '{code}' is already registered.")
        self.registeredAlgorithms[code] = algorithm

    def available_codes(self) -> List[str]:
        return list(self.registeredAlgorithms.keys())

    def get_algorithm(self, code: str) -> DecompositionAlgorithm:
        key = str(code).upper()
        if key not in self.registeredAlgorithms:
            raise ValueError(
                f"Unknown algorithm '{code}'. Available: "
                f"{', '.join(self.available_codes())}."
            )
        return self.registeredAlgorithms[key]

    def run(self, code: str, A) -> DecompositionResult:
        algorithm = self.get_algorithm(code)
        A = np.asarray(A, dtype=float)
        factors = algorithm.decompose(A)
        error = algorithm.verify(A, factors)
        tolerance = VERIFICATION_TOLERANCE * max(1.0, float(np.linalg.norm(A)))
        return DecompositionResult(
            algorithmCode=algorithm.code,
            isValid=bool(error <= tolerance),
            verificationError=error,
            factors=tuple(factors),
        )

    def rank(self, A) -> int:
        return rank_of_matrix(A)
