"""Decomposition service: registers algorithms and runs decompositions with verification."""

from dataclasses import dataclass, field

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization


@dataclass
class DecompositionResult:
    algorithmName: str
    isVerified: bool
    matrices: dict = field(default_factory=dict)


@dataclass
class _AlgorithmEntry:
    name: str
    func: object
    labels: tuple
    check: object  # callable(A, outputs) -> (lhs, rhs)


def _check_lu(A, outputs):
    L, U, P = outputs
    return P @ A, L @ U


def _check_qr(A, outputs):
    Q, R = outputs
    return Q @ R, A


def _check_urv(A, outputs):
    U, R, V = outputs
    return U @ R @ V.T, A


class DecompositionService:
    """Registry of decomposition algorithms. New algorithms can be registered
    without changing existing invocation interfaces."""

    def __init__(self):
        self._algorithms = {}
        self.register("LU", LU_factorization, ("L", "U", "P"), _check_lu)
        self.register("QR", gram_schmidt, ("Q", "R"), _check_qr)
        self.register("HR", householder_reflection, ("Q", "R"), _check_qr)
        self.register("GR", givens_rotation, ("Q", "R"), _check_qr)
        self.register("URV", URV_factorization, ("U", "R", "V"), _check_urv)

    def register(self, name, func, labels, check):
        self._algorithms[name.upper()] = _AlgorithmEntry(name.upper(), func, tuple(labels), check)

    @property
    def supportedAlgorithms(self):
        return list(self._algorithms.keys())

    def decompose(self, name, A):
        """Run the named algorithm on A and verify the result.

        Returns a DecompositionResult. Raises ValueError for unknown algorithms.
        """
        key = str(name).upper()
        if key not in self._algorithms:
            raise ValueError(
                f"Unknown algorithm '{name}'. Supported: {', '.join(self.supportedAlgorithms)}."
            )
        entry = self._algorithms[key]
        A = np.asarray(A, dtype=float)
        outputs = entry.func(A)
        lhs, rhs = entry.check(A, outputs)
        tol = 1e-8 * max(1.0, float(np.linalg.norm(A)))
        verified = bool(np.allclose(lhs, rhs, atol=tol, rtol=0.0))
        matrices = dict(zip(entry.labels, outputs))
        return DecompositionResult(algorithmName=key, isVerified=verified, matrices=matrices)
