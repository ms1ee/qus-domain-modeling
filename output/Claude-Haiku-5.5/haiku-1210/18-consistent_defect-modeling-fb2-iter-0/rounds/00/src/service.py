"""Decomposition service: registry of matrix decomposition algorithms and verification."""

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Tuple

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization


VERIFY_TOLERANCE = 1e-8


class DecompositionError(Exception):
    """Raised when a decomposition algorithm fails."""


@dataclass
class DecompositionResult:
    algorithmName: str
    isVerified: bool
    factors: Dict[str, np.ndarray] = field(default_factory=dict)


@dataclass
class DecompositionAlgorithm:
    name: str
    description: str
    factor_names: Tuple[str, ...]
    factorize: Callable[[np.ndarray], tuple]
    verify: Callable[[np.ndarray, tuple], bool]


def _close(lhs: np.ndarray, rhs: np.ndarray, reference: np.ndarray) -> bool:
    scale = max(1.0, float(np.max(np.abs(reference)))) if reference.size else 1.0
    if lhs.shape != rhs.shape:
        return False
    return float(np.max(np.abs(lhs - rhs))) <= VERIFY_TOLERANCE * scale


def _verify_lu(A: np.ndarray, factors: tuple) -> bool:
    L, U, P = factors
    return _close(P @ A, L @ U, A)


def _verify_qr(A: np.ndarray, factors: tuple) -> bool:
    Q, R = factors
    return _close(Q @ R, A, A)


def _verify_urv(A: np.ndarray, factors: tuple) -> bool:
    U, R, V = factors
    return _close(U @ R @ V.T, A, A)


class DecompositionService:
    """Registry-based service that runs and verifies decomposition algorithms."""

    def __init__(self) -> None:
        self._algorithms: Dict[str, DecompositionAlgorithm] = {}
        self._register_defaults()

    def _register_defaults(self) -> None:
        self.register(DecompositionAlgorithm(
            name="LU",
            description="LU decomposition with partial pivoting (P@A = L@U)",
            factor_names=("L", "U", "P"),
            factorize=LU_factorization,
            verify=_verify_lu,
        ))
        self.register(DecompositionAlgorithm(
            name="QR",
            description="QR decomposition based on Gram-Schmidt (A = Q@R)",
            factor_names=("Q", "R"),
            factorize=gram_schmidt,
            verify=_verify_qr,
        ))
        self.register(DecompositionAlgorithm(
            name="HR",
            description="Orthogonal reduction based on Householder reduction (A = Q@R)",
            factor_names=("Q", "R"),
            factorize=householder_reflection,
            verify=_verify_qr,
        ))
        self.register(DecompositionAlgorithm(
            name="GR",
            description="Orthogonal reduction based on Givens reduction (A = Q@R)",
            factor_names=("Q", "R"),
            factorize=givens_rotation,
            verify=_verify_qr,
        ))
        self.register(DecompositionAlgorithm(
            name="URV",
            description="URV decomposition (A = U@R@V.T)",
            factor_names=("U", "R", "V"),
            factorize=URV_factorization,
            verify=_verify_urv,
        ))

    def register(self, algorithm: DecompositionAlgorithm) -> None:
        """Register a new algorithm without changing the invocation interface."""
        self._algorithms[algorithm.name.upper()] = algorithm

    @property
    def registeredAlgorithmCount(self) -> int:
        return len(self._algorithms)

    def algorithm_names(self) -> List[str]:
        return list(self._algorithms.keys())

    def get_algorithm(self, name: str) -> DecompositionAlgorithm:
        key = name.upper()
        if key not in self._algorithms:
            raise KeyError(f"unknown algorithm '{name}'")
        return self._algorithms[key]

    def run(self, name: str, A: np.ndarray) -> DecompositionResult:
        """Run the named decomposition on A and verify the reconstruction."""
        algorithm = self.get_algorithm(name)
        A = np.asarray(A, dtype=float)
        try:
            factors = algorithm.factorize(A)
        except Exception as exc:  # noqa: BLE001 - report any numerical failure
            raise DecompositionError(str(exc)) from exc

        verified = bool(algorithm.verify(A, factors))
        named = {fname: np.asarray(arr) for fname, arr in zip(algorithm.factor_names, factors)}
        return DecompositionResult(
            algorithmName=algorithm.name,
            isVerified=verified,
            factors=named,
        )
