"""Decomposition service: algorithm registry and orchestration."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np

from model.Givens import givens_rotation
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.LU import LU_factorization
from model.URV import URV_factorization
from utils.auxiliary import rank_of_matrix
from utils.matrixFromFile import load_array


@dataclass(frozen=True)
class DecompositionAlgorithm:
    """A decomposition method registered with the service."""

    name: str
    description: str
    function: Callable[[np.ndarray], tuple]
    factor_labels: Tuple[str, ...]

    def compute(self, A: np.ndarray) -> List[Tuple[str, np.ndarray]]:
        outputs = self.function(A)
        if len(outputs) != len(self.factor_labels):
            raise RuntimeError(
                f"{self.name} returned {len(outputs)} factors, expected {len(self.factor_labels)}"
            )
        return [(label, np.asarray(arr, dtype=float)) for label, arr in zip(self.factor_labels, outputs)]


@dataclass
class DecompositionResult:
    """Outcome of one decomposition run."""

    algorithm_name: str
    rank: int
    computed_at: datetime
    input_matrix: np.ndarray
    factors: List[Tuple[str, np.ndarray]] = field(default_factory=list)


ALGORITHMS: Dict[str, DecompositionAlgorithm] = {
    "LU": DecompositionAlgorithm(
        "LU", "LU decomposition with partial pivoting (P @ A = L @ U)",
        LU_factorization, ("L", "U", "P"),
    ),
    "QR": DecompositionAlgorithm(
        "QR", "QR decomposition based on Gram-Schmidt orthogonalization",
        gram_schmidt, ("Q", "R"),
    ),
    "HR": DecompositionAlgorithm(
        "HR", "Orthogonal reduction based on Householder reflections (A = Q @ R)",
        householder_reflection, ("Q", "R"),
    ),
    "GR": DecompositionAlgorithm(
        "GR", "Orthogonal reduction based on Givens rotations (A = Q @ R)",
        givens_rotation, ("Q", "R"),
    ),
    "URV": DecompositionAlgorithm(
        "URV", "URV decomposition (A = U @ R @ V.T)",
        URV_factorization, ("U", "R", "V"),
    ),
}


class DecompositionService:
    """Dispatches decomposition requests to registered algorithms."""

    def __init__(self, service_name: str = "MatrixDecompositionService",
                 algorithms: Optional[Dict[str, DecompositionAlgorithm]] = None):
        self.service_name = service_name
        self._algorithms: Dict[str, DecompositionAlgorithm] = dict(algorithms or ALGORITHMS)

    def register(self, key: str, algorithm: DecompositionAlgorithm) -> None:
        """Add a new algorithm without changing existing invocation interfaces."""
        self._algorithms[key.upper()] = algorithm

    def supported_models(self) -> List[str]:
        return list(self._algorithms.keys())

    def decompose(self, model: str, A) -> DecompositionResult:
        key = str(model).upper()
        if key not in self._algorithms:
            raise ValueError(
                f"unsupported model {model!r}; expected one of {', '.join(self.supported_models())}"
            )
        matrix = np.asarray(A, dtype=float)
        if matrix.ndim != 2:
            raise ValueError("matrix must be two-dimensional")
        algorithm = self._algorithms[key]
        factors = algorithm.compute(matrix)
        rank = rank_of_matrix(matrix)
        return DecompositionResult(
            algorithm_name=algorithm.name,
            rank=rank,
            computed_at=datetime.now(),
            input_matrix=matrix,
            factors=factors,
        )

    def decompose_file(self, model: str, path: str) -> DecompositionResult:
        """Load a matrix from file and decompose it with the given model."""
        matrix = load_array(path, str(model).upper())
        return self.decompose(model, matrix)
