"""Decomposition service: registry of available matrix decomposition algorithms."""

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
class DecompositionAlgorithm:
    name: str
    description: str
    function: Callable
    factor_names: Tuple[str, ...]


@dataclass
class DecompositionResult:
    algorithmName: str
    computedRank: int
    factors: Dict[str, np.ndarray] = field(default_factory=dict)


class DecompositionService:
    """Offers the registered decomposition algorithms.

    New algorithms can be added with register() without changing existing
    invocation interfaces.
    """

    def __init__(self):
        self._algorithms: Dict[str, DecompositionAlgorithm] = {}
        self.register(DecompositionAlgorithm(
            "LU", "LU decomposition with partial pivoting (P @ A = L @ U)",
            LU_factorization, ("P", "L", "U")))
        self.register(DecompositionAlgorithm(
            "QR", "QR decomposition based on Gram-Schmidt orthogonalization",
            gram_schmidt, ("Q", "R")))
        self.register(DecompositionAlgorithm(
            "HR", "Orthogonal reduction based on Householder reflections",
            householder_reflection, ("Q", "R")))
        self.register(DecompositionAlgorithm(
            "GR", "Orthogonal reduction based on Givens rotations",
            givens_rotation, ("Q", "R")))
        self.register(DecompositionAlgorithm(
            "URV", "URV decomposition (A = U @ R @ V.T)",
            URV_factorization, ("U", "R", "V")))

    def register(self, algorithm: DecompositionAlgorithm):
        self._algorithms[algorithm.name.upper()] = algorithm

    @property
    def supportedAlgorithmNames(self) -> List[str]:
        return list(self._algorithms.keys())

    def get_algorithm(self, name: str) -> DecompositionAlgorithm:
        key = str(name).upper()
        if key not in self._algorithms:
            raise ValueError("unsupported algorithm '%s'; supported: %s"
                             % (name, ", ".join(self.supportedAlgorithmNames)))
        return self._algorithms[key]

    def decompose(self, name: str, A) -> DecompositionResult:
        algorithm = self.get_algorithm(name)
        A = np.asarray(A, dtype=float)
        outputs = algorithm.function(A)
        factors = dict(zip(algorithm.factor_names, outputs))
        return DecompositionResult(
            algorithmName=algorithm.name,
            computedRank=rank_of_matrix(A),
            factors=factors,
        )
