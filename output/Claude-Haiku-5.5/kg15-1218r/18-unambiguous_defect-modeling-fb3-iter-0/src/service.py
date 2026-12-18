"""Decomposition service: registers algorithms and runs them on matrices."""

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
    """Result of running one decomposition algorithm."""
    algorithmName: str
    rank: int
    factors: List[Tuple[str, np.ndarray]] = field(default_factory=list)


@dataclass
class DecompositionAlgorithm:
    """A registered decomposition algorithm."""
    name: str
    code: str
    compute: Callable[[np.ndarray], Tuple[np.ndarray, ...]]
    labels: Tuple[str, ...]


class DecompositionService:
    """Holds registered algorithms and executes them.

    New algorithms can be added with register() without changing the
    command-line interface.
    """

    def __init__(self):
        self.serviceName = "MatrixDecompositionService"
        self._algorithms: Dict[str, DecompositionAlgorithm] = {}
        self.register("LU", "LU decomposition", LU_factorization, ("L", "U", "P"))
        self.register("QR", "QR decomposition (Gram-Schmidt)", gram_schmidt, ("Q", "R"))
        self.register("HR", "Householder reduction", householder_reflection, ("Q", "R"))
        self.register("GR", "Givens reduction", givens_rotation, ("Q", "R"))
        self.register("URV", "URV decomposition", URV_factorization, ("U", "R", "V"))

    def register(self, code, name, compute, labels):
        self._algorithms[code] = DecompositionAlgorithm(
            name=name, code=code, compute=compute, labels=tuple(labels)
        )

    def names(self):
        return list(self._algorithms.keys())

    def run(self, code, A):
        if code not in self._algorithms:
            raise ValueError(f"unknown algorithm '{code}'")
        algo = self._algorithms[code]
        A = np.asarray(A, dtype=float)
        outputs = algo.compute(A)
        factors = [(label, np.asarray(mat, dtype=float))
                   for label, mat in zip(algo.labels, outputs)]
        return DecompositionResult(
            algorithmName=algo.name,
            rank=rank_of_matrix(A),
            factors=factors,
        )
