"""Decomposition service: algorithm registry and orchestration."""

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Tuple

import numpy as np

from errors import ValidationError, USAGE_INSTRUCTIONS
from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.auxiliary import rank_of_matrix
from utils.data_manager import DataManager


@dataclass
class DecompositionAlgorithm:
    code: str
    name: str
    function: Callable
    factor_names: Tuple[str, ...]


@dataclass
class DecompositionResult:
    algorithm_code: str
    rank: int
    factors: Dict[str, np.ndarray] = field(default_factory=dict)


class DecompositionService:
    """Runs registered decomposition algorithms on matrices."""

    def __init__(self, data_manager=None):
        self.data_manager = data_manager or DataManager()
        self._algorithms: Dict[str, DecompositionAlgorithm] = {}
        self.register(DecompositionAlgorithm("LU", "LU decomposition", LU_factorization, ("L", "U", "P")))
        self.register(DecompositionAlgorithm("QR", "QR decomposition (Gram-Schmidt)", gram_schmidt, ("Q", "R")))
        self.register(DecompositionAlgorithm("HR", "Householder reduction", householder_reflection, ("Q", "R")))
        self.register(DecompositionAlgorithm("GR", "Givens reduction", givens_rotation, ("Q", "R")))
        self.register(DecompositionAlgorithm("URV", "URV decomposition", URV_factorization, ("U", "R", "V")))

    def register(self, algorithm):
        """Register an algorithm under its code (new algorithms can be added freely)."""
        self._algorithms[algorithm.code.upper()] = algorithm

    @property
    def supported_algorithm_codes(self) -> List[str]:
        return list(self._algorithms.keys())

    def get_algorithm(self, code):
        key = str(code).strip().upper() if code is not None else ""
        if key not in self._algorithms:
            raise ValidationError(
                f"unsupported algorithm {code!r}; supported: {', '.join(self.supported_algorithm_codes)}",
                USAGE_INSTRUCTIONS,
            )
        return self._algorithms[key]

    def decompose(self, code, A) -> DecompositionResult:
        algorithm = self.get_algorithm(code)
        matrix = np.asarray(A, dtype=float)
        outputs = algorithm.function(matrix)
        factors = dict(zip(algorithm.factor_names, outputs))
        rank = rank_of_matrix(matrix)
        return DecompositionResult(algorithm_code=algorithm.code, rank=rank, factors=factors)

    def load_and_decompose(self, code, path) -> DecompositionResult:
        algorithm = self.get_algorithm(code)
        A = self.data_manager.load_matrix(path, algorithm.code)
        return self.decompose(algorithm.code, A)
