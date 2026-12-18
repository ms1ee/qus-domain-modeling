"""Decomposition service: dispatches requests to registered algorithms."""

from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional

import numpy as np

from model.algorithms import DecompositionAlgorithm, default_algorithms
from utils.auxiliary import rank_of_matrix


@dataclass
class DecompositionResult:
    """Outcome of one decomposition run."""

    algorithmCode: str
    rank: int
    factors: Dict[str, np.ndarray] = field(default_factory=dict)


class DecompositionService:
    """Provides the registered matrix decomposition algorithms."""

    def __init__(self, algorithms: Optional[Iterable[DecompositionAlgorithm]] = None):
        if algorithms is None:
            algorithms = default_algorithms()
        self._algorithms: Dict[str, DecompositionAlgorithm] = {}
        for algorithm in algorithms:
            self.register(algorithm)

    @property
    def supportedAlgorithmCodes(self) -> List[str]:
        return list(self._algorithms.keys())

    def register(self, algorithm: DecompositionAlgorithm) -> None:
        """Register an algorithm under its code."""
        self._algorithms[algorithm.code.upper()] = algorithm

    def get_algorithm(self, code: str) -> DecompositionAlgorithm:
        key = code.upper()
        if key not in self._algorithms:
            raise ValueError(
                f"unsupported algorithm '{code}'; expected one of "
                f"{', '.join(self.supportedAlgorithmCodes)}"
            )
        return self._algorithms[key]

    def decompose(self, code: str, A) -> DecompositionResult:
        """Run the algorithm identified by ``code`` on matrix ``A``."""
        algorithm = self.get_algorithm(code)
        matrix = np.asarray(A, dtype=float)
        factors = algorithm.decompose(matrix)
        if len(factors) != len(algorithm.factor_names):
            raise RuntimeError(f"algorithm {algorithm.code} returned an unexpected number of factors")
        named = {name: np.asarray(value, dtype=float)
                 for name, value in zip(algorithm.factor_names, factors)}
        return DecompositionResult(
            algorithmCode=algorithm.code,
            rank=rank_of_matrix(matrix),
            factors=named,
        )
