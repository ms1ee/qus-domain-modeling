"""Decomposition service: registry of algorithms and verified results."""

from dataclasses import dataclass
from typing import Callable, List, Tuple

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization


@dataclass(frozen=True)
class DecompositionAlgorithm:
    name: str
    description: str
    factor_names: Tuple[str, ...]
    factorize: Callable[[np.ndarray], tuple]
    reconstruct: Callable[[tuple], np.ndarray]


@dataclass
class DecompositionResult:
    algorithm_name: str
    factor_names: Tuple[str, ...]
    factors: tuple
    is_verified: bool


def _reconstruct_lu(factors):
    L, U, P = factors
    return P.T @ L @ U


def _reconstruct_product(factors):
    Q, R = factors
    return Q @ R


def _reconstruct_urv(factors):
    U, R, V = factors
    return U @ R @ V.T


def _default_algorithms():
    return [
        DecompositionAlgorithm(
            name="LU",
            description="LU decomposition with partial pivoting (P@A = L@U)",
            factor_names=("L", "U", "P"),
            factorize=LU_factorization,
            reconstruct=_reconstruct_lu,
        ),
        DecompositionAlgorithm(
            name="QR",
            description="QR decomposition based on Gram-Schmidt",
            factor_names=("Q", "R"),
            factorize=gram_schmidt,
            reconstruct=_reconstruct_product,
        ),
        DecompositionAlgorithm(
            name="HR",
            description="Orthogonal reduction based on Householder Reduction",
            factor_names=("Q", "R"),
            factorize=householder_reflection,
            reconstruct=_reconstruct_product,
        ),
        DecompositionAlgorithm(
            name="GR",
            description="Orthogonal reduction based on Givens Reduction",
            factor_names=("Q", "R"),
            factorize=givens_rotation,
            reconstruct=_reconstruct_product,
        ),
        DecompositionAlgorithm(
            name="URV",
            description="URV decomposition (A = U@R@V.T, column pivoting)",
            factor_names=("U", "R", "V"),
            factorize=URV_factorization,
            reconstruct=_reconstruct_urv,
        ),
    ]


class DecompositionService:
    """Dispatches decomposition requests to registered algorithms."""

    def __init__(self):
        self._algorithms = {}
        for algorithm in _default_algorithms():
            self.register(algorithm)

    def register(self, algorithm):
        """Register a new algorithm; existing interfaces are unaffected."""
        self._algorithms[algorithm.name.upper()] = algorithm

    @property
    def supported_algorithms(self) -> List[str]:
        return list(self._algorithms.keys())

    def get_algorithm(self, name):
        key = str(name).upper()
        if key not in self._algorithms:
            raise ValueError(
                f"Unknown algorithm '{name}'. Supported: {', '.join(self.supported_algorithms)}"
            )
        return self._algorithms[key]

    def decompose(self, algorithm_name, matrix) -> DecompositionResult:
        algorithm = self.get_algorithm(algorithm_name)
        A = np.asarray(matrix, dtype=float)
        factors = algorithm.factorize(A)
        reconstructed = algorithm.reconstruct(factors)

        scale = 1.0
        if A.size:
            scale = max(1.0, float(np.max(np.abs(A))))
        verified = bool(
            reconstructed.shape == A.shape
            and np.allclose(reconstructed, A, rtol=0.0, atol=1e-8 * scale)
        )
        return DecompositionResult(
            algorithm_name=algorithm.name,
            factor_names=algorithm.factor_names,
            factors=tuple(factors),
            is_verified=verified,
        )
