"""Decomposition service: registry of algorithms and dispatch."""

from dataclasses import dataclass
from typing import Callable, Dict, List, Tuple

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.auxiliary import rank_of_matrix
from utils.errors import ValidationError


@dataclass(frozen=True)
class DecompositionAlgorithm:
    name: str
    description: str
    factor_labels: Tuple[str, ...]
    function: Callable


@dataclass
class DecompositionResult:
    algorithm: str
    factors: Dict[str, np.ndarray]
    rank: int
    status: str


class DecompositionService:
    """Dispatches decomposition requests to registered algorithms."""

    serviceName = "MatrixDecompositionService"

    def __init__(self):
        self._algorithms: Dict[str, DecompositionAlgorithm] = {}
        self._register_defaults()

    def _register_defaults(self):
        self.register(DecompositionAlgorithm(
            "LU", "LU decomposition with partial pivoting", ("L", "U", "P"),
            LU_factorization))
        self.register(DecompositionAlgorithm(
            "QR", "QR decomposition based on Gram-Schmidt", ("Q", "R"),
            gram_schmidt))
        self.register(DecompositionAlgorithm(
            "HR", "Orthogonal reduction based on Householder reflections", ("Q", "R"),
            householder_reflection))
        self.register(DecompositionAlgorithm(
            "GR", "Orthogonal reduction based on Givens rotations", ("Q", "R"),
            givens_rotation))
        self.register(DecompositionAlgorithm(
            "URV", "URV decomposition", ("U", "R", "V"),
            URV_factorization))

    def register(self, algorithm: DecompositionAlgorithm):
        key = algorithm.name.upper()
        if key in self._algorithms:
            raise ValueError(f"algorithm '{key}' is already registered")
        self._algorithms[key] = algorithm

    def supported_models(self) -> List[str]:
        return list(self._algorithms.keys())

    def get_algorithm(self, model: str) -> DecompositionAlgorithm:
        key = (model or "").upper()
        if key not in self._algorithms:
            raise ValidationError(
                f"Unsupported model '{model}'.",
                f"Supported models: {', '.join(self.supported_models())}",
            )
        return self._algorithms[key]

    def decompose(self, model: str, A) -> DecompositionResult:
        algorithm = self.get_algorithm(model)
        matrix = np.asarray(A, dtype=float)
        outputs = algorithm.function(matrix)
        factors = dict(zip(algorithm.factor_labels, outputs))
        rank = rank_of_matrix(matrix)
        return DecompositionResult(algorithm.name, factors, rank, "success")
