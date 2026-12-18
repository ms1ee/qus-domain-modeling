"""Algorithm wrapper classes used by the decomposition service."""

from .LU import LU_factorization
from .Gram_Schmidt import gram_schmidt
from .HouseHold import householder_reflection
from .Givens import givens_rotation
from .URV import URV_factorization


class DecompositionAlgorithm:
    """Base class for decomposition algorithms."""

    name = ""
    code = ""
    factorNames = ()

    def __init__(self, tolerance=1e-12):
        self.tolerance = float(tolerance)

    def decompose(self, A):
        raise NotImplementedError


class LUDecomposition(DecompositionAlgorithm):
    name = "LU decomposition"
    code = "LU"
    factorNames = ("L", "U", "P")

    def decompose(self, A):
        return LU_factorization(A)


class QRDecomposition(DecompositionAlgorithm):
    name = "QR decomposition (Gram-Schmidt)"
    code = "QR"
    factorNames = ("Q", "R")

    def decompose(self, A):
        return gram_schmidt(A)


class HRDecomposition(DecompositionAlgorithm):
    name = "Orthogonal reduction (Householder)"
    code = "HR"
    factorNames = ("Q", "R")

    def decompose(self, A):
        return householder_reflection(A)


class GRDecomposition(DecompositionAlgorithm):
    name = "Orthogonal reduction (Givens)"
    code = "GR"
    factorNames = ("Q", "R")

    def decompose(self, A):
        return givens_rotation(A)


class URVDecomposition(DecompositionAlgorithm):
    name = "URV decomposition"
    code = "URV"
    factorNames = ("U", "R", "V")

    def decompose(self, A):
        return URV_factorization(A)
