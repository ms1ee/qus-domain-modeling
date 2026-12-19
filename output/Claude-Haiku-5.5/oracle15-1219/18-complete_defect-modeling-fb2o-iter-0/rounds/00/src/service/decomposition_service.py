"""Decomposition service: registry of algorithms and result construction."""

from dataclasses import dataclass
from typing import Callable, Dict, Iterable, List, Optional, Tuple

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.auxiliary import rank_of_matrix


@dataclass(frozen=True)
class DecompositionAlgorithm:
    """Describes one decomposition algorithm."""

    code: str
    name: str
    factor_names: Tuple[str, ...]
    function: Callable[[np.ndarray], tuple]


@dataclass
class DecompositionResult:
    """Result of running a decomposition algorithm on a matrix."""

    algorithm_code: str
    factor_names: List[str]
    rank: int
    factors: Tuple[np.ndarray, ...]


def _default_algorithms() -> List[DecompositionAlgorithm]:
    return [
        DecompositionAlgorithm("LU", "LU decomposition",
                               ("L", "U", "P"), LU_factorization),
        DecompositionAlgorithm("QR", "QR decomposition based on Gram-Schmidt",
                               ("Q", "R"), gram_schmidt),
        DecompositionAlgorithm("HR", "Orthogonal reduction based on Householder Reduction",
                               ("Q", "R"), householder_reflection),
        DecompositionAlgorithm("GR", "Orthogonal reduction based on Givens Reduction",
                               ("Q", "R"), givens_rotation),
        DecompositionAlgorithm("URV", "URV decomposition",
                               ("U", "R", "V"), URV_factorization),
    ]


class DecompositionService:
    """Provides matrix decomposition algorithms by code."""

    def __init__(self, algorithms: Optional[Iterable[DecompositionAlgorithm]] = None):
        if algorithms is None:
            algorithms = _default_algorithms()
        self._algorithms: Dict[str, DecompositionAlgorithm] = {}
        for algorithm in algorithms:
            self.register(algorithm)

    def register(self, algorithm: DecompositionAlgorithm) -> None:
        """Add (or replace) an algorithm without affecting existing ones."""
        self._algorithms[algorithm.code.upper()] = algorithm

    @property
    def supported_algorithm_codes(self) -> List[str]:
        return list(self._algorithms.keys())

    def get_algorithm(self, code: str) -> DecompositionAlgorithm:
        key = str(code).upper()
        if key not in self._algorithms:
            raise ValueError(
                f"unsupported algorithm '{code}'; expected one of "
                f"{', '.join(self.supported_algorithm_codes)}")
        return self._algorithms[key]

    def decompose(self, code: str, A) -> DecompositionResult:
        algorithm = self.get_algorithm(code)
        matrix = np.asarray(A, dtype=float)
        if matrix.ndim != 2 or matrix.size == 0:
            raise ValueError("matrix must be a non-empty 2-D array")
        factors = tuple(algorithm.function(matrix))
        if len(factors) != len(algorithm.factor_names):
            raise RuntimeError(
                f"algorithm {algorithm.code} returned {len(factors)} factors, "
                f"expected {len(algorithm.factor_names)}")
        return DecompositionResult(
            algorithm_code=algorithm.code,
            factor_names=list(algorithm.factor_names),
            rank=rank_of_matrix(matrix),
            factors=factors,
        )
