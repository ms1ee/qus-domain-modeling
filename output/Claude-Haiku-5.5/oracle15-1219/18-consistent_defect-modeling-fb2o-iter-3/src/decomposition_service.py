"""Decomposition service: registry of algorithms and result production."""

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Tuple

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.auxiliary import rank_of_matrix


@dataclass
class DecompositionResult:
    """Factors produced by a decomposition and the rank of the input matrix."""
    factors: List[np.ndarray] = field(default_factory=list)
    rank: int = 0
    labels: Tuple[str, ...] = ()


@dataclass(frozen=True)
class DecompositionAlgorithm:
    """Description of a registered decomposition algorithm."""
    name: str
    factor_labels: Tuple[str, ...]
    function: Callable


class DecompositionService:
    """Dispatches decomposition requests to registered algorithms."""

    def __init__(self):
        self._algorithms: Dict[str, DecompositionAlgorithm] = {}
        self.register("LU", ("L", "U", "P"), LU_factorization)
        self.register("QR", ("Q", "R"), gram_schmidt)
        self.register("HR", ("Q", "R"), householder_reflection)
        self.register("GR", ("Q", "R"), givens_rotation)
        self.register("URV", ("U", "R", "V"), URV_factorization)

    def register(self, name, factor_labels, function):
        """Register a new algorithm without changing existing ones."""
        key = name.upper()
        self._algorithms[key] = DecompositionAlgorithm(key, tuple(factor_labels), function)

    @property
    def supported_algorithm_count(self):
        return len(self._algorithms)

    def supported_algorithms(self):
        return list(self._algorithms.keys())

    def decompose(self, model, A):
        """Run the algorithm named `model` on matrix A and return a DecompositionResult."""
        key = model.upper()
        if key not in self._algorithms:
            raise ValueError(
                f"unknown algorithm '{model}'; expected one of "
                f"{', '.join(self.supported_algorithms())}"
            )
        algorithm = self._algorithms[key]
        factors = algorithm.function(A)
        return DecompositionResult(
            factors=[np.asarray(f, dtype=float) for f in factors],
            rank=rank_of_matrix(A),
            labels=algorithm.factor_labels,
        )
