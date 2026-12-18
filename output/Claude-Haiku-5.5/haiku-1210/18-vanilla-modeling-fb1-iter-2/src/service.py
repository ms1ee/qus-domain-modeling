"""Matrix decomposition service: algorithm registry and result container."""

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Sequence, Tuple

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.auxiliary import rank_of_matrix


@dataclass
class DecompositionResult:
    """Factors produced by a decomposition, with their labels and the matrix rank."""

    factors: List[np.ndarray]
    labels: List[str]
    rank: int


@dataclass
class DecompositionAlgorithm:
    """Describes a decomposition algorithm available through the service."""

    code: str
    name: str
    runner: Callable[[np.ndarray], Tuple[Sequence[str], Sequence[np.ndarray]]]

    def run(self, A):
        labels, factors = self.runner(A)
        return DecompositionResult(
            factors=[np.asarray(f) for f in factors],
            labels=list(labels),
            rank=rank_of_matrix(A),
        )


def _run_lu(A):
    L, U, P = LU_factorization(A)
    return ("P", "L", "U"), (P, L, U)


def _run_qr(A):
    Q, R = gram_schmidt(A)
    return ("Q", "R"), (Q, R)


def _run_hr(A):
    Q, R = householder_reflection(A)
    return ("Q", "R"), (Q, R)


def _run_gr(A):
    Q, R = givens_rotation(A)
    return ("Q", "R"), (Q, R)


def _run_urv(A):
    U, R, V = URV_factorization(A)
    return ("U", "R", "V"), (U, R, V)


class MatrixDecompositionService:
    """Dispatches decomposition requests to registered algorithms."""

    def __init__(self, serviceName="MatrixDecompositionService"):
        self.serviceName = serviceName
        self._algorithms: Dict[str, DecompositionAlgorithm] = {}
        self._register_defaults()

    def _register_defaults(self):
        self.register(DecompositionAlgorithm("LU", "LU decomposition", _run_lu))
        self.register(DecompositionAlgorithm("QR", "QR decomposition (Gram-Schmidt)", _run_qr))
        self.register(DecompositionAlgorithm("HR", "Householder reduction", _run_hr))
        self.register(DecompositionAlgorithm("GR", "Givens reduction", _run_gr))
        self.register(DecompositionAlgorithm("URV", "URV decomposition", _run_urv))

    def register(self, algorithm: DecompositionAlgorithm):
        """Add or replace an algorithm; existing invocation interfaces are unaffected."""
        self._algorithms[algorithm.code.upper()] = algorithm

    def available_codes(self):
        return list(self._algorithms.keys())

    def get_algorithm(self, code):
        key = str(code).upper()
        if key not in self._algorithms:
            raise ValueError(
                f"unknown algorithm '{code}'; available: {', '.join(self.available_codes())}"
            )
        return self._algorithms[key]

    def decompose(self, code, A) -> DecompositionResult:
        algorithm = self.get_algorithm(code)
        return algorithm.run(np.asarray(A, dtype=float))
