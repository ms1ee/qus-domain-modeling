"""Decomposition service: algorithm registry and decomposition dispatch."""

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
    """Description of a registered decomposition algorithm."""

    code: str
    name: str
    factor_names: Tuple[str, ...]
    function: Callable


@dataclass
class DecompositionResult:
    """Result of a decomposition: algorithm code, factors, and matrix rank."""

    algorithm_code: str
    factors: List[np.ndarray] = field(default_factory=list)
    rank: int = 0


class DecompositionService:
    """Provides registered decomposition algorithms and runs them on matrices."""

    def __init__(self):
        self.service_name = "MatrixDecompositionService"
        self._algorithms: Dict[str, DecompositionAlgorithm] = {}
        self._register_defaults()

    def _register_defaults(self):
        self.register(DecompositionAlgorithm("LU", "LU decomposition",
                                             ("L", "U", "P"), LU_factorization))
        self.register(DecompositionAlgorithm("QR", "QR decomposition based on Gram-Schmidt",
                                             ("Q", "R"), gram_schmidt))
        self.register(DecompositionAlgorithm("HR", "Orthogonal reduction based on Householder Reduction",
                                             ("Q", "R"), householder_reflection))
        self.register(DecompositionAlgorithm("GR", "Orthogonal reduction based on Givens Reduction",
                                             ("Q", "R"), givens_rotation))
        self.register(DecompositionAlgorithm("URV", "URV decomposition",
                                             ("U", "R", "V"), URV_factorization))

    def register(self, algorithm: DecompositionAlgorithm):
        """Register a new algorithm; existing invocation interfaces are unaffected."""
        self._algorithms[algorithm.code.upper()] = algorithm

    def codes(self) -> List[str]:
        return list(self._algorithms.keys())

    def get_algorithm(self, code: str) -> DecompositionAlgorithm:
        key = str(code).upper()
        if key not in self._algorithms:
            raise ValueError(
                f"Unknown model '{code}'. Allowed values: {', '.join(self.codes())}."
            )
        return self._algorithms[key]

    def decompose(self, code: str, A) -> DecompositionResult:
        """Run the algorithm identified by code on matrix A."""
        algorithm = self.get_algorithm(code)
        matrix = np.array(A, dtype=float)
        factors = [np.asarray(f, dtype=float) for f in algorithm.function(matrix)]
        rank = rank_of_matrix(matrix)
        return DecompositionResult(algorithm_code=algorithm.code,
                                   factors=factors, rank=rank)
