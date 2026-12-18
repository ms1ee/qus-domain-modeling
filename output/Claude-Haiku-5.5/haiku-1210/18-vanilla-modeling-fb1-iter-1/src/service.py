"""Decomposition service: selects an algorithm, runs it and verifies the result."""

from dataclasses import dataclass, field

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization

VERIFY_ATOL = 1e-8


@dataclass
class DecompositionResult:
    algorithm_name: str
    factors: list = field(default_factory=list)  # list of (label, numpy.ndarray)
    is_verified: bool = False


class DecompositionService:
    """Dispatches decomposition requests to the algorithm registered for a model name."""

    def __init__(self):
        self.service_name = "DecompositionService"
        self._algorithms = {
            "LU": self._run_lu,
            "QR": self._run_qr,
            "HR": self._run_hr,
            "GR": self._run_gr,
            "URV": self._run_urv,
        }

    def supported_models(self):
        return tuple(self._algorithms.keys())

    def decompose(self, model, A):
        if model not in self._algorithms:
            raise ValueError(
                f"unsupported model '{model}'; expected one of {', '.join(self.supported_models())}"
            )
        A = np.asarray(A, dtype=float)
        return self._algorithms[model](A)

    @staticmethod
    def _close(lhs, rhs):
        return bool(np.allclose(lhs, rhs, atol=VERIFY_ATOL))

    def _run_lu(self, A):
        L, U, P = LU_factorization(A)
        verified = self._close(L @ U, P @ A)
        return DecompositionResult("LU", [("L", L), ("U", U), ("P", P)], verified)

    def _run_qr(self, A):
        Q, R = gram_schmidt(A)
        verified = self._close(Q @ R, A)
        return DecompositionResult("QR", [("Q", Q), ("R", R)], verified)

    def _run_hr(self, A):
        Q, R = householder_reflection(A)
        verified = self._close(Q @ R, A)
        return DecompositionResult("HR", [("Q", Q), ("R", R)], verified)

    def _run_gr(self, A):
        Q, R = givens_rotation(A)
        verified = self._close(Q @ R, A)
        return DecompositionResult("GR", [("Q", Q), ("R", R)], verified)

    def _run_urv(self, A):
        U, R, V = URV_factorization(A)
        verified = self._close(U @ R @ V.T, A)
        return DecompositionResult("URV", [("U", U), ("R", R), ("V", V)], verified)
