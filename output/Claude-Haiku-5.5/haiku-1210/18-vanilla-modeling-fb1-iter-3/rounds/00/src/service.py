"""Decomposition service: algorithm registry, dispatch, and verification."""

from dataclasses import dataclass, field
from typing import Callable, List, Tuple

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization


def _close(lhs, rhs, reference):
    scale = max(1.0, float(np.max(np.abs(reference)))) if np.size(reference) else 1.0
    return bool(np.allclose(lhs, rhs, rtol=0.0, atol=1e-8 * scale))


def _verify_lu(factors, A):
    L, U, P = factors
    return _close(P @ A, L @ U, A)


def _verify_qr(factors, A):
    Q, R = factors
    return _close(Q @ R, A, A)


def _verify_urv(factors, A):
    U, R, V = factors
    return _close(U @ R @ V.T, A, A)


@dataclass
class DecompositionAlgorithm:
    """Describes one decomposition algorithm and how to verify it."""
    name: str
    description: str
    run: Callable[[np.ndarray], Tuple]
    factor_names: Tuple[str, ...]
    verify: Callable[[Tuple, np.ndarray], bool]


@dataclass
class DecompositionResult:
    """Outcome of applying one algorithm to one matrix."""
    algorithmName: str
    factors: Tuple = field(default_factory=tuple)
    factorNames: Tuple[str, ...] = field(default_factory=tuple)
    isVerified: bool = False

    @property
    def algorithm_name(self):
        return self.algorithmName

    @property
    def is_verified(self):
        return self.isVerified


_ALGORITHMS = [
    DecompositionAlgorithm(
        name="LU",
        description="LU decomposition with partial pivoting (P @ A = L @ U)",
        run=LU_factorization,
        factor_names=("L", "U", "P"),
        verify=_verify_lu,
    ),
    DecompositionAlgorithm(
        name="QR",
        description="QR decomposition based on Gram-Schmidt (A = Q @ R)",
        run=gram_schmidt,
        factor_names=("Q", "R"),
        verify=_verify_qr,
    ),
    DecompositionAlgorithm(
        name="HR",
        description="Orthogonal reduction based on Householder reflections (A = Q @ R)",
        run=householder_reflection,
        factor_names=("Q", "R"),
        verify=_verify_qr,
    ),
    DecompositionAlgorithm(
        name="GR",
        description="Orthogonal reduction based on Givens rotations (A = Q @ R)",
        run=givens_rotation,
        factor_names=("Q", "R"),
        verify=_verify_qr,
    ),
    DecompositionAlgorithm(
        name="URV",
        description="URV decomposition (A = U @ R @ V.T)",
        run=URV_factorization,
        factor_names=("U", "R", "V"),
        verify=_verify_urv,
    ),
]


class DecompositionService:
    """Dispatches decomposition requests to registered algorithms."""

    def __init__(self):
        self._algorithms = {spec.name: spec for spec in _ALGORITHMS}

    @property
    def supportedAlgorithmNames(self) -> List[str]:
        return list(self._algorithms.keys())

    @property
    def supported_algorithm_names(self) -> List[str]:
        return self.supportedAlgorithmNames

    def get_algorithm(self, name: str) -> DecompositionAlgorithm:
        key = str(name).upper()
        if key not in self._algorithms:
            raise ValueError(
                "unknown algorithm %r; expected one of %s"
                % (name, ", ".join(self.supported_algorithm_names))
            )
        return self._algorithms[key]

    def register(self, algorithm: DecompositionAlgorithm):
        """Register an additional algorithm without changing existing interfaces."""
        self._algorithms[algorithm.name.upper()] = algorithm

    def decompose(self, name: str, A) -> DecompositionResult:
        spec = self.get_algorithm(name)
        matrix = np.asarray(A, dtype=float)
        factors = tuple(spec.run(matrix))
        verified = spec.verify(factors, matrix)
        return DecompositionResult(
            algorithmName=spec.name,
            factors=factors,
            factorNames=spec.factor_names,
            isVerified=verified,
        )
