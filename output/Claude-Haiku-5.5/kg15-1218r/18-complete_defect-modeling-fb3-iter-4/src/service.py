"""Decomposition service: algorithm registry and dispatch."""
import time
from dataclasses import dataclass
from typing import Callable, Dict, Tuple

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization


@dataclass(frozen=True)
class DecompositionAlgorithm:
    """A registered decomposition algorithm."""
    name: str
    description: str
    factor_names: Tuple[str, ...]
    compute: Callable[[np.ndarray], tuple]


@dataclass
class DecompositionResult:
    """Output of a decomposition run."""
    algorithm_name: str
    factor_names: Tuple[str, ...]
    factors: Tuple[np.ndarray, ...]
    computation_time_ms: int


def default_algorithms():
    return [
        DecompositionAlgorithm(
            "LU", "LU decomposition with partial pivoting (PA = LU)",
            ("L", "U", "P"), LU_factorization),
        DecompositionAlgorithm(
            "QR", "QR decomposition based on Gram-Schmidt (A = QR)",
            ("Q", "R"), gram_schmidt),
        DecompositionAlgorithm(
            "HR", "Orthogonal reduction based on Householder reflections (A = QR)",
            ("Q", "R"), householder_reflection),
        DecompositionAlgorithm(
            "GR", "Orthogonal reduction based on Givens rotations (A = QR)",
            ("Q", "R"), givens_rotation),
        DecompositionAlgorithm(
            "URV", "URV decomposition (A = U R V^T)",
            ("U", "R", "V"), URV_factorization),
    ]


class DecompositionService:
    """Registry of decomposition algorithms with dispatch by name."""

    def __init__(self, registry_name="MatrixDecompositionRegistry"):
        self.registry_name = registry_name
        self._algorithms: Dict[str, DecompositionAlgorithm] = {}
        for algorithm in default_algorithms():
            self.register(algorithm)

    def register(self, algorithm):
        key = algorithm.name.upper()
        if key in self._algorithms:
            raise ValueError(f"algorithm '{key}' is already registered")
        self._algorithms[key] = algorithm

    def algorithm_names(self):
        return list(self._algorithms.keys())

    def get(self, name):
        key = str(name).upper()
        if key not in self._algorithms:
            raise ValueError(
                f"unknown algorithm '{name}'; available: "
                + ", ".join(self.algorithm_names())
            )
        return self._algorithms[key]

    def decompose(self, name, matrix):
        algorithm = self.get(name)
        A = np.asarray(matrix, dtype=float)
        start = time.perf_counter()
        factors = tuple(np.asarray(f, dtype=float) for f in algorithm.compute(A))
        elapsed_ms = int(round((time.perf_counter() - start) * 1000))
        if len(factors) != len(algorithm.factor_names):
            raise ValueError(f"{algorithm.name} produced an unexpected number of factors")
        return DecompositionResult(
            algorithm_name=algorithm.name,
            factor_names=algorithm.factor_names,
            factors=factors,
            computation_time_ms=elapsed_ms,
        )
