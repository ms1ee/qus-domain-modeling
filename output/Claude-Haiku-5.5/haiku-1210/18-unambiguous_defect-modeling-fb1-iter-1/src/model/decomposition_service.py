"""Decomposition service: registry of algorithms and result production."""

from dataclasses import dataclass
from typing import Callable, Dict, List, Sequence, Tuple

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.auxiliary import rank_of_matrix


@dataclass(frozen=True)
class DecompositionAlgorithm:
    """A registered decomposition algorithm."""
    code: str
    name: str
    factorize: Callable[[np.ndarray], Tuple[np.ndarray, ...]]
    factor_names: Tuple[str, ...]
    reconstruct: Callable[[Tuple[np.ndarray, ...]], np.ndarray]


@dataclass
class DecompositionResult:
    """Result of running one decomposition algorithm on a matrix."""
    algorithm_code: str
    factors: Dict[str, np.ndarray]
    rank: int
    residual: float


class DecompositionService:
    """Provides the available decomposition algorithms and runs them."""

    def __init__(self):
        self._algorithms: Dict[str, DecompositionAlgorithm] = {}
        self._register_defaults()

    def _register_defaults(self) -> None:
        self.register(
            "LU", "LU decomposition", LU_factorization,
            ("L", "U", "P"),
            lambda F: F[2].T @ F[0] @ F[1],          # P^T L U = A
        )
        self.register(
            "QR", "QR decomposition based on Gram-Schmidt", gram_schmidt,
            ("Q", "R"),
            lambda F: F[0] @ F[1],
        )
        self.register(
            "HR", "Orthogonal reduction based on Householder Reduction",
            householder_reflection, ("Q", "R"),
            lambda F: F[0] @ F[1],
        )
        self.register(
            "GR", "Orthogonal reduction based on Givens Reduction",
            givens_rotation, ("Q", "R"),
            lambda F: F[0] @ F[1],
        )
        self.register(
            "URV", "URV decomposition", URV_factorization,
            ("U", "R", "V"),
            lambda F: F[0] @ F[1] @ F[2].T,
        )

    def register(self, code: str, name: str, factorize, factor_names: Sequence[str],
                 reconstruct) -> None:
        """Register a new algorithm. Existing invocation interfaces are unaffected."""
        key = code.upper()
        self._algorithms[key] = DecompositionAlgorithm(
            code=key,
            name=name,
            factorize=factorize,
            factor_names=tuple(factor_names),
            reconstruct=reconstruct,
        )

    @property
    def supported_algorithm_codes(self) -> List[str]:
        return list(self._algorithms.keys())

    def get_algorithm(self, code: str) -> DecompositionAlgorithm:
        key = str(code).upper()
        if key not in self._algorithms:
            raise ValueError(
                f"unsupported algorithm '{code}'; "
                f"choose from {', '.join(self.supported_algorithm_codes)}"
            )
        return self._algorithms[key]

    def decompose(self, code: str, A) -> DecompositionResult:
        """Run the algorithm `code` on matrix A and return its result."""
        algorithm = self.get_algorithm(code)
        matrix = np.asarray(A, dtype=float)
        factors_tuple = algorithm.factorize(matrix)
        factors = dict(zip(algorithm.factor_names, factors_tuple))

        if matrix.size == 0:
            residual = 0.0
        else:
            recon = algorithm.reconstruct(factors_tuple)
            residual = float(np.max(np.abs(matrix - recon)))

        return DecompositionResult(
            algorithm_code=algorithm.code,
            factors=factors,
            rank=rank_of_matrix(matrix),
            residual=residual,
        )
