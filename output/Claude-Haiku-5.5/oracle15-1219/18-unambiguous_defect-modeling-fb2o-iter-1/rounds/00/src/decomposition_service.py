"""Decomposition service: registers algorithms and produces decomposition results."""

from dataclasses import dataclass, field
from typing import Callable, Dict, Tuple

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.auxiliary import rank_of_matrix


@dataclass
class DecompositionAlgorithm:
    """A registered decomposition algorithm."""
    code: str
    name: str
    compute: Callable[[np.ndarray], tuple]
    factor_names: Tuple[str, ...]
    residual: Callable[[np.ndarray, tuple], float]


@dataclass
class DecompositionResult:
    """Outcome of running one algorithm on one matrix."""
    algorithmCode: str
    rank: int
    residualError: float
    factors: Dict[str, np.ndarray] = field(default_factory=dict)


def _residual_lu(A, factors):
    L, U, P = factors
    return float(np.linalg.norm(P @ A - L @ U))


def _residual_two_factor(A, factors):
    Q, R = factors
    return float(np.linalg.norm(A - Q @ R))


def _residual_urv(A, factors):
    U, R, V = factors
    return float(np.linalg.norm(A - U @ R @ V.T))


class DecompositionService:
    """Registry and runner for matrix decomposition algorithms."""

    def __init__(self):
        self.name = "MatrixDecompositionService"
        self._algorithms: Dict[str, DecompositionAlgorithm] = {}
        self._register_defaults()

    def _register_defaults(self):
        self.register(DecompositionAlgorithm(
            "LU", "LU decomposition", LU_factorization, ("L", "U", "P"), _residual_lu))
        self.register(DecompositionAlgorithm(
            "QR", "QR decomposition (Gram-Schmidt)", gram_schmidt, ("Q", "R"), _residual_two_factor))
        self.register(DecompositionAlgorithm(
            "HR", "Orthogonal reduction (Householder)", householder_reflection, ("Q", "R"), _residual_two_factor))
        self.register(DecompositionAlgorithm(
            "GR", "Orthogonal reduction (Givens)", givens_rotation, ("Q", "R"), _residual_two_factor))
        self.register(DecompositionAlgorithm(
            "URV", "URV decomposition", URV_factorization, ("U", "R", "V"), _residual_urv))

    def register(self, algorithm: DecompositionAlgorithm):
        """Register (or replace) an algorithm; existing codes remain valid."""
        self._algorithms[algorithm.code.upper()] = algorithm

    def available_codes(self):
        return list(self._algorithms.keys())

    def get_algorithm(self, code):
        key = str(code).upper()
        if key not in self._algorithms:
            raise ValueError(
                f"Unknown algorithm '{code}'. Available: {', '.join(self.available_codes())}"
            )
        return self._algorithms[key]

    def run(self, code, A) -> DecompositionResult:
        """Run the algorithm identified by code on matrix A."""
        algorithm = self.get_algorithm(code)
        A = np.array(A, dtype=float)
        factors = algorithm.compute(A)
        residual = algorithm.residual(A, factors)
        rank = rank_of_matrix(A)
        return DecompositionResult(
            algorithmCode=algorithm.code,
            rank=rank,
            residualError=residual,
            factors=dict(zip(algorithm.factor_names, factors)),
        )
