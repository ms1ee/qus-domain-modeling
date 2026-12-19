import time
from dataclasses import dataclass
from typing import Callable, Dict, List, Tuple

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
    function: Callable[[np.ndarray], tuple]
    factor_labels: Tuple[str, ...]

    def decompose(self, matrix: np.ndarray) -> tuple:
        return self.function(matrix)


@dataclass
class DecompositionResult:
    algorithm_name: str
    computation_time_ms: float
    factors: List[Tuple[str, np.ndarray]]


def _default_algorithms() -> List[DecompositionAlgorithm]:
    return [
        DecompositionAlgorithm(
            "LU", "LU decomposition with partial pivoting (PA = LU)",
            LU_factorization, ("L", "U", "P")),
        DecompositionAlgorithm(
            "QR", "QR decomposition based on Gram-Schmidt",
            gram_schmidt, ("Q", "R")),
        DecompositionAlgorithm(
            "HR", "Orthogonal reduction based on Householder Reduction (A = QR)",
            householder_reflection, ("Q", "R")),
        DecompositionAlgorithm(
            "GR", "Orthogonal reduction based on Givens Reduction (A = QR)",
            givens_rotation, ("Q", "R")),
        DecompositionAlgorithm(
            "URV", "URV decomposition (A = U R V^T)",
            URV_factorization, ("U", "R", "V")),
    ]


class DecompositionService:
    def __init__(self):
        self._algorithms: Dict[str, DecompositionAlgorithm] = {}
        for algorithm in _default_algorithms():
            self.register(algorithm)

    @property
    def supported_algorithms(self) -> List[str]:
        return list(self._algorithms.keys())

    def register(self, algorithm: DecompositionAlgorithm) -> None:
        self._algorithms[algorithm.name.upper()] = algorithm

    def get_algorithm(self, name: str) -> DecompositionAlgorithm:
        key = name.strip().upper()
        if key not in self._algorithms:
            raise ValueError(
                f"unsupported algorithm '{name}'; supported: "
                + ", ".join(self.supported_algorithms))
        return self._algorithms[key]

    def run(self, name: str, matrix: np.ndarray) -> DecompositionResult:
        algorithm = self.get_algorithm(name)
        start = time.perf_counter()
        factors = algorithm.decompose(matrix)
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        labelled = [
            (label, np.asarray(factor, dtype=float))
            for label, factor in zip(algorithm.factor_labels, factors)
        ]
        return DecompositionResult(algorithm.name, elapsed_ms, labelled)
