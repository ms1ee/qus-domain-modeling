"""Decomposition service: registry of algorithms and uniform execution."""

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

import numpy as np

from model.Gram_Schmidt import gram_schmidt
from model.Givens import givens_rotation
from model.HouseHold import householder_reflection
from model.LU import LU_factorization
from model.URV import URV_factorization


@dataclass(frozen=True)
class DecompositionAlgorithm:
    """Describes one decomposition algorithm.

    compute:  function A -> tuple of factors (order matches factor_names)
    residual: function (A, factors dict) -> matrix that should be ~0
    """

    algorithm_code: str
    full_name: str
    factor_names: Tuple[str, ...]
    compute: Callable[[np.ndarray], tuple]
    residual: Callable[[np.ndarray, Dict[str, np.ndarray]], np.ndarray]

    def run(self, A: np.ndarray) -> Dict[str, np.ndarray]:
        values = self.compute(A)
        return dict(zip(self.factor_names, values))


@dataclass
class DecompositionResult:
    algorithm_code: str
    success: bool
    factors: Dict[str, np.ndarray] = field(default_factory=dict)
    residual_error: Optional[float] = None
    error_message: Optional[str] = None


def _lu_residual(A, f):
    return f["P"] @ A - f["L"] @ f["U"]


def _qr_residual(A, f):
    return A - f["Q"] @ f["R"]


def _urv_residual(A, f):
    return A - f["U"] @ f["R"] @ f["V"].T


def _default_algorithms() -> List[DecompositionAlgorithm]:
    return [
        DecompositionAlgorithm(
            "LU", "LU decomposition (partial pivoting)",
            ("L", "U", "P"), LU_factorization, _lu_residual,
        ),
        DecompositionAlgorithm(
            "QR", "QR decomposition based on Gram-Schmidt",
            ("Q", "R"), gram_schmidt, _qr_residual,
        ),
        DecompositionAlgorithm(
            "HR", "Orthogonal reduction based on Householder reduction",
            ("Q", "R"), householder_reflection, _qr_residual,
        ),
        DecompositionAlgorithm(
            "GR", "Orthogonal reduction based on Givens reduction",
            ("Q", "R"), givens_rotation, _qr_residual,
        ),
        DecompositionAlgorithm(
            "URV", "URV decomposition",
            ("U", "R", "V"), URV_factorization, _urv_residual,
        ),
    ]


class DecompositionService:
    """Dispatches decomposition requests to registered algorithms."""

    def __init__(self):
        self._algorithms: Dict[str, DecompositionAlgorithm] = {}
        for algorithm in _default_algorithms():
            self.register(algorithm)

    @property
    def supported_algorithms(self) -> List[str]:
        return list(self._algorithms.keys())

    def register(self, algorithm: DecompositionAlgorithm) -> None:
        self._algorithms[algorithm.algorithm_code.upper()] = algorithm

    def get_algorithm(self, code: str) -> DecompositionAlgorithm:
        key = str(code).upper()
        if key not in self._algorithms:
            raise ValueError(
                f"Unsupported algorithm '{code}'. "
                f"Supported: {', '.join(self.supported_algorithms)}"
            )
        return self._algorithms[key]

    def decompose(self, code: str, A) -> DecompositionResult:
        try:
            algorithm = self.get_algorithm(code)
        except ValueError as exc:
            return DecompositionResult(str(code), False, error_message=str(exc))

        matrix = np.asarray(A, dtype=float)
        try:
            factors = algorithm.run(matrix)
            residual = algorithm.residual(matrix, factors)
            error = float(np.max(np.abs(residual))) if residual.size else 0.0
            return DecompositionResult(
                algorithm.algorithm_code, True, factors, residual_error=error
            )
        except (ValueError, np.linalg.LinAlgError) as exc:
            return DecompositionResult(
                algorithm.algorithm_code, False, error_message=str(exc)
            )
