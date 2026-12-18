"""Decomposition service: dispatches to algorithms and verifies results."""

from dataclasses import dataclass

import numpy as np

from model.Givens import givens_rotation
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.LU import LU_factorization
from model.URV import URV_factorization
from utils.config import SUPPORTED_MODELS


VERIFICATION_TOLERANCE = 1e-8


@dataclass(frozen=True)
class DecompositionAlgorithm:
    code: str
    name: str


@dataclass
class DecompositionResult:
    algorithmCode: str
    residualError: float
    isVerified: bool
    factorNames: tuple
    factors: tuple


ALGORITHMS = {
    "LU": DecompositionAlgorithm("LU", "LU decomposition"),
    "QR": DecompositionAlgorithm("QR", "QR decomposition based on Gram-Schmidt"),
    "HR": DecompositionAlgorithm("HR", "Orthogonal reduction based on Householder Reduction"),
    "GR": DecompositionAlgorithm("GR", "Orthogonal reduction based on Givens Reduction"),
    "URV": DecompositionAlgorithm("URV", "URV decomposition"),
}


def _residual_lu(A):
    L, U, P = LU_factorization(A)
    factors = (L, U, P)
    residual = np.linalg.norm(P @ A - L @ U, "fro")
    return factors, ("L", "U", "P"), residual


def _residual_qr(A):
    Q, R = gram_schmidt(A)
    residual = np.linalg.norm(A - Q @ R, "fro")
    return (Q, R), ("Q", "R"), residual


def _residual_hr(A):
    Q, R = householder_reflection(A)
    residual = np.linalg.norm(A - Q @ R, "fro")
    return (Q, R), ("Q", "R"), residual


def _residual_gr(A):
    Q, R = givens_rotation(A)
    residual = np.linalg.norm(A - Q @ R, "fro")
    return (Q, R), ("Q", "R"), residual


def _residual_urv(A):
    U, R, V = URV_factorization(A)
    residual = np.linalg.norm(A - U @ R @ V.T, "fro")
    return (U, R, V), ("U", "R", "V"), residual


_DISPATCH = {
    "LU": _residual_lu,
    "QR": _residual_qr,
    "HR": _residual_hr,
    "GR": _residual_gr,
    "URV": _residual_urv,
}


class DecompositionService:
    """Selects a decomposition algorithm, runs it, and verifies the result."""

    serviceName = "MatrixDecompositionService"

    def available_algorithms(self):
        return [ALGORITHMS[code] for code in SUPPORTED_MODELS]

    def decompose(self, algorithm_code, A):
        code = str(algorithm_code).upper()
        if code not in _DISPATCH:
            raise ValueError(
                f"unknown algorithm '{algorithm_code}'; expected one of {', '.join(SUPPORTED_MODELS)}"
            )
        A = np.asarray(A, dtype=float)
        factors, factor_names, residual = _DISPATCH[code](A)
        scale = max(1.0, float(np.linalg.norm(A, "fro")))
        verified = bool(np.isfinite(residual) and residual <= VERIFICATION_TOLERANCE * scale)
        return DecompositionResult(
            algorithmCode=code,
            residualError=float(residual),
            isVerified=verified,
            factorNames=factor_names,
            factors=factors,
        )
