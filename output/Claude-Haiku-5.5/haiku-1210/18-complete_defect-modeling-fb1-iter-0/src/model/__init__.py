"""Decomposition algorithms and the algorithm registry used by the service layer."""

from .LU import LU_factorization
from .Gram_Schmidt import gram_schmidt
from .HouseHold import householder_reflection
from .Givens import givens_rotation
from .URV import URV_factorization

import numpy as np

# Registry of supported algorithms. Adding a new algorithm only requires
# adding an entry here (and its output labels / verifier below).
ALGORITHMS = {
    "LU": LU_factorization,
    "QR": gram_schmidt,
    "HR": householder_reflection,
    "GR": givens_rotation,
    "URV": URV_factorization,
}

# Human-readable names for the outputs of each algorithm, in return order.
OUTPUT_LABELS = {
    "LU": ("L", "U", "P"),
    "QR": ("Q", "R"),
    "HR": ("Q", "R"),
    "GR": ("Q", "R"),
    "URV": ("U", "R", "V"),
}

ALGORITHM_NAMES = {
    "LU": "LU decomposition",
    "QR": "QR decomposition (Gram-Schmidt)",
    "HR": "Orthogonal reduction (Householder)",
    "GR": "Orthogonal reduction (Givens)",
    "URV": "URV decomposition",
}


def supported_models():
    """Return the list of supported algorithm codes."""
    return list(ALGORITHMS.keys())


def decompose(model, A):
    """Run the decomposition algorithm identified by `model` on matrix A."""
    if model not in ALGORITHMS:
        raise ValueError(f"unknown model '{model}'")
    return ALGORITHMS[model](A)


def verify(model, A, result):
    """Check that the factors reproduce the original matrix A."""
    A = np.asarray(A, dtype=float)
    scale = max(1.0, float(np.linalg.norm(A)))
    tol = 1e-8 * scale
    if model == "LU":
        L, U, P = result
        return np.allclose(P @ A, L @ U, atol=tol)
    if model == "URV":
        U, R, V = result
        return np.allclose(U @ R @ V.T, A, atol=tol)
    Q, R = result
    return np.allclose(Q @ R, A, atol=tol)


__all__ = [
    "LU_factorization",
    "gram_schmidt",
    "householder_reflection",
    "givens_rotation",
    "URV_factorization",
    "ALGORITHMS",
    "OUTPUT_LABELS",
    "ALGORITHM_NAMES",
    "supported_models",
    "decompose",
    "verify",
]
