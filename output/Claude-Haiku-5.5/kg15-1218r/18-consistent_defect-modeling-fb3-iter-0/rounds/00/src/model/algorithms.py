"""Decomposition algorithm descriptors.

Each algorithm exposes its display name, its code, the names of the factors
it returns, and a ``decompose`` method. New algorithms can be added by
subclassing ``DecompositionAlgorithm`` and registering them with the service.
"""

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization


class DecompositionAlgorithm:
    """Base class for decomposition algorithms."""

    name = ""
    code = ""
    factor_names = ()

    def decompose(self, A):
        """Return a tuple of factors matching ``factor_names``."""
        raise NotImplementedError


class LUDecomposition(DecompositionAlgorithm):
    name = "LU decomposition"
    code = "LU"
    factor_names = ("L", "U", "P")

    def decompose(self, A):
        return LU_factorization(A)


class QRDecomposition(DecompositionAlgorithm):
    name = "QR decomposition (Gram-Schmidt)"
    code = "QR"
    factor_names = ("Q", "R")

    def decompose(self, A):
        return gram_schmidt(A)


class HRDecomposition(DecompositionAlgorithm):
    name = "Orthogonal reduction (Householder)"
    code = "HR"
    factor_names = ("Q", "R")

    def decompose(self, A):
        return householder_reflection(A)


class GRDecomposition(DecompositionAlgorithm):
    name = "Orthogonal reduction (Givens)"
    code = "GR"
    factor_names = ("Q", "R")

    def decompose(self, A):
        return givens_rotation(A)


class URVDecomposition(DecompositionAlgorithm):
    name = "URV decomposition"
    code = "URV"
    factor_names = ("U", "R", "V")

    def decompose(self, A):
        return URV_factorization(A)


def default_algorithms():
    """Return a new list containing every built-in algorithm."""
    return [
        LUDecomposition(),
        QRDecomposition(),
        HRDecomposition(),
        GRDecomposition(),
        URVDecomposition(),
    ]
