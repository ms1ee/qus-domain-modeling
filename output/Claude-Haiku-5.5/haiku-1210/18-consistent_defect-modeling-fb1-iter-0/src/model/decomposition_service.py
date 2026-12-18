"""Decomposition service: registry of algorithms and their invocation."""

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Tuple

import numpy as np

from utils.auxiliary import rank_of_matrix

from .Gram_Schmidt import gram_schmidt
from .Givens import givens_rotation
from .HouseHold import householder_reflection
from .LU import LU_factorization
from .URV import URV_factorization


@dataclass(frozen=True)
class DecompositionAlgorithm:
    code: str
    name: str
    function: Callable[[np.ndarray], tuple]
    output_names: Tuple[str, ...]


@dataclass
class DecompositionResult:
    algorithmCode: str
    rank: int
    matrices: Dict[str, np.ndarray] = field(default_factory=dict)


class DecompositionService:
    """Manages the available decomposition algorithms.

    New algorithms can be added with register() without changing existing
    invocation interfaces.
    """

    def __init__(self):
        self._algorithms: Dict[str, DecompositionAlgorithm] = {}
        self.register(DecompositionAlgorithm(
            "LU", "LU decomposition", LU_factorization, ("L", "U", "P")))
        self.register(DecompositionAlgorithm(
            "QR", "QR decomposition (Gram-Schmidt)", gram_schmidt, ("Q", "R")))
        self.register(DecompositionAlgorithm(
            "HR", "Orthogonal reduction (Householder)", householder_reflection, ("Q", "R")))
        self.register(DecompositionAlgorithm(
            "GR", "Orthogonal reduction (Givens)", givens_rotation, ("Q", "R")))
        self.register(DecompositionAlgorithm(
            "URV", "URV decomposition", URV_factorization, ("U", "R", "V")))

    @property
    def supportedAlgorithmCodes(self) -> List[str]:
        return list(self._algorithms.keys())

    def register(self, algorithm: DecompositionAlgorithm) -> None:
        self._algorithms[algorithm.code.upper()] = algorithm

    def is_supported(self, code: str) -> bool:
        return isinstance(code, str) and code.strip().upper() in self._algorithms

    def get_algorithm(self, code: str) -> DecompositionAlgorithm:
        key = code.strip().upper()
        if key not in self._algorithms:
            raise ValueError(f"unsupported algorithm '{code}'")
        return self._algorithms[key]

    def decompose(self, code: str, A) -> DecompositionResult:
        algorithm = self.get_algorithm(code)
        matrix = np.array(A, dtype=float)
        outputs = algorithm.function(matrix)
        matrices = {name: np.asarray(value, dtype=float)
                    for name, value in zip(algorithm.output_names, outputs)}
        return DecompositionResult(
            algorithmCode=algorithm.code,
            rank=rank_of_matrix(matrix),
            matrices=matrices,
        )
