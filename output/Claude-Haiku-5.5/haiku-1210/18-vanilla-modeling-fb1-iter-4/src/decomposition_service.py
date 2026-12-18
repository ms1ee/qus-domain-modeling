"""Decomposition service: registers algorithms and runs them on matrices."""

from dataclasses import dataclass, field

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.auxiliary import rank_of_matrix

VERIFY_ATOL = 1e-8


@dataclass
class DecompositionAlgorithm:
    """A registered decomposition algorithm."""
    name: str
    code: str
    function: object
    factor_names: list
    verifier: object


@dataclass
class DecompositionResult:
    """Outcome of running a decomposition algorithm on a matrix."""
    algorithm_name: str
    rank: int
    is_verified: bool
    factors: list = field(default_factory=list)  # list of (name, ndarray)


def _verify_lu(A, factors):
    L, U, P = factors
    return bool(np.allclose(P @ A, L @ U, atol=VERIFY_ATOL))


def _verify_qr(A, factors):
    Q, R = factors
    return bool(np.allclose(Q @ R, A, atol=VERIFY_ATOL))


def _verify_urv(A, factors):
    U, R, V = factors
    return bool(np.allclose(U @ R @ V.T, A, atol=VERIFY_ATOL))


class DecompositionService:
    """Holds the registry of decomposition algorithms."""

    def __init__(self):
        self._algorithms = {}
        self.register(DecompositionAlgorithm(
            "LU decomposition", "LU", LU_factorization, ["L", "U", "P"], _verify_lu))
        self.register(DecompositionAlgorithm(
            "QR decomposition (Gram-Schmidt)", "QR", gram_schmidt, ["Q", "R"], _verify_qr))
        self.register(DecompositionAlgorithm(
            "Householder reduction", "HR", householder_reflection, ["Q", "R"], _verify_qr))
        self.register(DecompositionAlgorithm(
            "Givens reduction", "GR", givens_rotation, ["Q", "R"], _verify_qr))
        self.register(DecompositionAlgorithm(
            "URV decomposition", "URV", URV_factorization, ["U", "R", "V"], _verify_urv))

    def register(self, algorithm):
        """Register (or replace) a decomposition algorithm by its code."""
        self._algorithms[algorithm.code.upper()] = algorithm

    @property
    def supported_models(self):
        return list(self._algorithms.keys())

    def decompose(self, model, A):
        """Run the algorithm identified by `model` on matrix A."""
        code = str(model).strip().upper()
        if code not in self._algorithms:
            raise ValueError(
                f"unsupported model '{model}'; choose one of {', '.join(self.supported_models)}"
            )
        algorithm = self._algorithms[code]
        A = np.asarray(A, dtype=float)
        raw = algorithm.function(A)
        factors = [(name, np.asarray(arr)) for name, arr in zip(algorithm.factor_names, raw)]
        verified = algorithm.verifier(A, [arr for _, arr in factors])
        return DecompositionResult(
            algorithm_name=algorithm.name,
            rank=rank_of_matrix(A),
            is_verified=verified,
            factors=factors,
        )
