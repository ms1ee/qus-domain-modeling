"""Decomposition service: registry that maps algorithm codes to implementations."""

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Tuple

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.auxiliary import rank_of_matrix


@dataclass(frozen=True)
class DecompositionAlgorithm:
    """Describes one decomposition algorithm.

    `run` returns a tuple of matrices in the order given by `factor_names`.
    """
    code: str
    full_name: str
    run: Callable[[np.ndarray], tuple]
    factor_names: Tuple[str, ...]


@dataclass
class DecompositionResult:
    """Result of a decomposition: named factor matrices and the matrix rank."""
    algorithm_code: str
    rank: int
    factors: List[Tuple[str, np.ndarray]] = field(default_factory=list)


class DecompositionService:
    """Registry and dispatcher for matrix decomposition algorithms.

    New algorithms can be added with `register` without changing the
    existing invocation interface.
    """

    def __init__(self):
        self._algorithms: Dict[str, DecompositionAlgorithm] = {}
        self._register_defaults()

    def _register_defaults(self):
        self.register(DecompositionAlgorithm(
            "LU", "LU decomposition", LU_factorization, ("L", "U", "P")))
        self.register(DecompositionAlgorithm(
            "QR", "QR decomposition (Gram-Schmidt)", gram_schmidt, ("Q", "R")))
        self.register(DecompositionAlgorithm(
            "HR", "Orthogonal reduction (Householder)", householder_reflection,
            ("Q", "R")))
        self.register(DecompositionAlgorithm(
            "GR", "Orthogonal reduction (Givens)", givens_rotation, ("Q", "R")))
        self.register(DecompositionAlgorithm(
            "URV", "URV decomposition", URV_factorization, ("U", "R", "V")))

    def register(self, algorithm: DecompositionAlgorithm):
        """Add or replace an algorithm in the registry."""
        self._algorithms[algorithm.code.upper()] = algorithm

    def available_codes(self):
        return sorted(self._algorithms.keys())

    def get_algorithm(self, code: str) -> DecompositionAlgorithm:
        key = str(code).upper()
        if key not in self._algorithms:
            raise KeyError(
                f"unknown algorithm '{code}'; available: "
                + ", ".join(self.available_codes()))
        return self._algorithms[key]

    def decompose(self, code: str, A) -> DecompositionResult:
        """Run the algorithm identified by `code` on matrix A."""
        algorithm = self.get_algorithm(code)
        A = np.asarray(A, dtype=float)
        if A.ndim != 2:
            raise ValueError("matrix must be two-dimensional")
        outputs = algorithm.run(A)
        if len(outputs) != len(algorithm.factor_names):
            raise ValueError("algorithm returned an unexpected number of factors")
        factors = list(zip(algorithm.factor_names, outputs))
        return DecompositionResult(
            algorithm_code=algorithm.code,
            rank=rank_of_matrix(A),
            factors=factors,
        )
