"""Algorithm registry: maps algorithm names to decomposition functions."""

from dataclasses import dataclass, field
from typing import Callable, List, Tuple

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization


@dataclass
class DecompositionResult:
    """Result of running one decomposition algorithm on a matrix."""

    algorithm_name: str
    factors: List[Tuple[str, np.ndarray]] = field(default_factory=list)


@dataclass(frozen=True)
class DecompositionAlgorithm:
    """A matrix decomposition algorithm available to the toolkit."""

    name: str
    description: str
    function: Callable
    factor_labels: Tuple[str, ...]

    def run(self, A):
        outputs = self.function(A)
        if len(outputs) != len(self.factor_labels):
            raise RuntimeError(
                f"{self.name} returned {len(outputs)} factors, "
                f"expected {len(self.factor_labels)}"
            )
        factors = [
            (label, np.asarray(value, dtype=float))
            for label, value in zip(self.factor_labels, outputs)
        ]
        return DecompositionResult(self.name, factors)


class AlgorithmRegistry:
    """Holds the available decomposition algorithms, keyed by name."""

    def __init__(self):
        self._algorithms = {}
        self.register(DecompositionAlgorithm(
            name="LU",
            description="LU decomposition with partial pivoting (P @ A = L @ U)",
            function=LU_factorization,
            factor_labels=("L", "U", "P"),
        ))
        self.register(DecompositionAlgorithm(
            name="QR",
            description="QR decomposition based on Gram-Schmidt (A = Q @ R)",
            function=gram_schmidt,
            factor_labels=("Q", "R"),
        ))
        self.register(DecompositionAlgorithm(
            name="HR",
            description="Orthogonal reduction based on Householder reduction (A = Q @ R)",
            function=householder_reflection,
            factor_labels=("Q", "R"),
        ))
        self.register(DecompositionAlgorithm(
            name="GR",
            description="Orthogonal reduction based on Givens reduction (A = Q @ R)",
            function=givens_rotation,
            factor_labels=("Q", "R"),
        ))
        self.register(DecompositionAlgorithm(
            name="URV",
            description="URV decomposition (A = U @ R @ V.T, R lower triangular)",
            function=URV_factorization,
            factor_labels=("U", "R", "V"),
        ))

    def register(self, algorithm):
        key = algorithm.name.upper()
        if key in self._algorithms:
            raise ValueError(f"Algorithm '{key}' is already registered")
        self._algorithms[key] = algorithm

    def get(self, name):
        key = str(name).upper()
        if key not in self._algorithms:
            raise ValueError(
                f"Unknown algorithm '{name}'. Supported: "
                + ", ".join(self._algorithms)
            )
        return self._algorithms[key]

    def names(self):
        return list(self._algorithms)

    def all(self):
        return list(self._algorithms.values())
