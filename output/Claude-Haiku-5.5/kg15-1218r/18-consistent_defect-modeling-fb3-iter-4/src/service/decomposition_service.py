"""Decomposition service: registry of algorithms and their results."""

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Tuple

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization


def _close(X, Y, A):
    scale = max(1.0, float(np.linalg.norm(np.asarray(A, dtype=float))))
    return bool(np.allclose(X, Y, rtol=1e-7, atol=1e-9 * scale))


def _orthonormal(Q):
    k = Q.shape[1]
    return bool(np.allclose(Q.T @ Q, np.eye(k), atol=1e-8))


def _verify_lu(A, L, U, P):
    return _close(P @ A, L @ U, A)


def _verify_qr(A, Q, R):
    return _close(Q @ R, A, A) and _orthonormal(Q)


def _verify_urv(A, U, R, V):
    return _close(U @ R @ V.T, A, A) and _orthonormal(U) and _orthonormal(V)


@dataclass(frozen=True)
class DecompositionAlgorithm:
    name: str
    description: str
    function: Callable
    factor_names: Tuple[str, ...]
    verifier: Callable


@dataclass
class DecompositionResult:
    algorithmName: str
    isVerified: bool
    factors: Dict[str, np.ndarray] = field(default_factory=dict)


class DecompositionService:
    """Dispatches matrix decompositions by algorithm name."""

    def __init__(self):
        self._algorithms: Dict[str, DecompositionAlgorithm] = {}
        self._register_defaults()

    def _register_defaults(self):
        self.register(DecompositionAlgorithm(
            name="LU",
            description="LU decomposition with partial pivoting (P @ A = L @ U)",
            function=LU_factorization,
            factor_names=("L", "U", "P"),
            verifier=_verify_lu,
        ))
        self.register(DecompositionAlgorithm(
            name="QR",
            description="QR decomposition based on Gram-Schmidt (A = Q @ R)",
            function=gram_schmidt,
            factor_names=("Q", "R"),
            verifier=_verify_qr,
        ))
        self.register(DecompositionAlgorithm(
            name="HR",
            description="Orthogonal reduction based on Householder reflections (A = Q @ R)",
            function=householder_reflection,
            factor_names=("Q", "R"),
            verifier=_verify_qr,
        ))
        self.register(DecompositionAlgorithm(
            name="GR",
            description="Orthogonal reduction based on Givens rotations (A = Q @ R)",
            function=givens_rotation,
            factor_names=("Q", "R"),
            verifier=_verify_qr,
        ))
        self.register(DecompositionAlgorithm(
            name="URV",
            description="URV decomposition (A = U @ R @ V.T)",
            function=URV_factorization,
            factor_names=("U", "R", "V"),
            verifier=_verify_urv,
        ))

    def register(self, algorithm: DecompositionAlgorithm):
        """Register a new algorithm without changing the invocation interface."""
        self._algorithms[algorithm.name.upper()] = algorithm

    @property
    def supportedAlgorithmNames(self) -> List[str]:
        return list(self._algorithms.keys())

    def get_algorithm(self, name: str) -> DecompositionAlgorithm:
        key = str(name).upper()
        if key not in self._algorithms:
            raise ValueError(
                f"unknown algorithm '{name}'; supported: {', '.join(self.supportedAlgorithmNames)}"
            )
        return self._algorithms[key]

    def run(self, name: str, A) -> DecompositionResult:
        """Run the named decomposition on A and return the result."""
        algorithm = self.get_algorithm(name)
        A = np.array(A, dtype=float, copy=True)
        outputs = algorithm.function(A)
        factors = dict(zip(algorithm.factor_names, outputs))
        verified = algorithm.verifier(A, *outputs)
        return DecompositionResult(
            algorithmName=algorithm.name,
            isVerified=verified,
            factors=factors,
        )
