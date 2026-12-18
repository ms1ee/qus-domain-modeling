"""Decomposition service: registry of algorithms and verified results."""
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Tuple

import numpy as np

from .LU import LU_factorization
from .Gram_Schmidt import gram_schmidt
from .HouseHold import householder_reflection
from .Givens import givens_rotation
from .URV import URV_factorization


@dataclass
class DecompositionResult:
    algorithmName: str
    factors: Tuple[np.ndarray, ...] = field(default_factory=tuple)
    factorNames: Tuple[str, ...] = field(default_factory=tuple)
    isVerified: bool = False


@dataclass
class DecompositionAlgorithm:
    name: str
    description: str
    function: Callable
    factorNames: Tuple[str, ...]
    verifier: Callable


def _tolerance(A: np.ndarray) -> float:
    return 1e-8 * max(1.0, float(np.linalg.norm(A)))


def _verify_lu(A, factors) -> bool:
    L, U, P = factors
    return bool(np.allclose(P @ A, L @ U, atol=_tolerance(A)))


def _verify_qr(A, factors) -> bool:
    Q, R = factors
    ok = np.allclose(Q @ R, A, atol=_tolerance(A))
    ok = ok and np.allclose(Q.T @ Q, np.eye(Q.shape[1]), atol=1e-8)
    return bool(ok)


def _verify_urv(A, factors) -> bool:
    U, R, V = factors
    ok = np.allclose(U @ R @ V.T, A, atol=_tolerance(A))
    ok = ok and np.allclose(U.T @ U, np.eye(U.shape[0]), atol=1e-8)
    ok = ok and np.allclose(V.T @ V, np.eye(V.shape[0]), atol=1e-8)
    return bool(ok)


class DecompositionService:
    def __init__(self):
        self._algorithms: Dict[str, DecompositionAlgorithm] = {}
        self.register(DecompositionAlgorithm(
            "LU", "LU decomposition with partial pivoting",
            LU_factorization, ("L", "U", "P"), _verify_lu))
        self.register(DecompositionAlgorithm(
            "QR", "QR decomposition based on Gram-Schmidt",
            gram_schmidt, ("Q", "R"), _verify_qr))
        self.register(DecompositionAlgorithm(
            "HR", "Orthogonal reduction based on Householder reflections",
            householder_reflection, ("Q", "R"), _verify_qr))
        self.register(DecompositionAlgorithm(
            "GR", "Orthogonal reduction based on Givens rotations",
            givens_rotation, ("Q", "R"), _verify_qr))
        self.register(DecompositionAlgorithm(
            "URV", "URV decomposition",
            URV_factorization, ("U", "R", "V"), _verify_urv))

    def register(self, algorithm: DecompositionAlgorithm) -> None:
        """Add a new algorithm without changing the existing interface."""
        self._algorithms[algorithm.name.upper()] = algorithm

    @property
    def supportedModels(self) -> List[str]:
        return list(self._algorithms.keys())

    def describe(self, model: str) -> str:
        return self._get(model).description

    def _get(self, model: str) -> DecompositionAlgorithm:
        key = str(model).upper()
        if key not in self._algorithms:
            raise ValueError(
                f"unsupported model '{model}'; choose from "
                f"{', '.join(self.supportedModels)}"
            )
        return self._algorithms[key]

    def decompose(self, model: str, A) -> DecompositionResult:
        algorithm = self._get(model)
        A = np.asarray(A, dtype=float)
        factors = algorithm.function(A)
        factors = tuple(np.asarray(f, dtype=float) for f in factors)
        verified = algorithm.verifier(A, factors)
        return DecompositionResult(
            algorithmName=algorithm.name,
            factors=factors,
            factorNames=algorithm.factorNames,
            isVerified=verified,
        )
