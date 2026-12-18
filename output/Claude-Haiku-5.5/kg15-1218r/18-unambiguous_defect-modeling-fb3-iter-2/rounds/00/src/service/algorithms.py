"""Concrete decomposition algorithms."""

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from service.base import DecompositionAlgorithm


class LUAlgorithm(DecompositionAlgorithm):
    name = "LU"
    description = "LU decomposition with partial pivoting (PA = LU)"
    factorNames = ("P", "L", "U")

    def _factorize(self, A):
        L, U, P = LU_factorization(A)
        return (P, L, U)


class QRAlgorithm(DecompositionAlgorithm):
    name = "QR"
    description = "QR decomposition based on Gram-Schmidt orthogonalization"
    factorNames = ("Q", "R")

    def _factorize(self, A):
        Q, R = gram_schmidt(A)
        return (Q, R)


class HRAlgorithm(DecompositionAlgorithm):
    name = "HR"
    description = "Orthogonal reduction based on Householder Reduction"
    factorNames = ("Q", "R")

    def _factorize(self, A):
        Q, R = householder_reflection(A)
        return (Q, R)


class GRAlgorithm(DecompositionAlgorithm):
    name = "GR"
    description = "Orthogonal reduction based on Givens Reduction"
    factorNames = ("Q", "R")

    def _factorize(self, A):
        Q, R = givens_rotation(A)
        return (Q, R)


class URVAlgorithm(DecompositionAlgorithm):
    name = "URV"
    description = "URV decomposition (A = U R V^T)"
    factorNames = ("U", "R", "V")

    def _factorize(self, A):
        U, R, V = URV_factorization(A)
        return (U, R, V)


def default_algorithms():
    """Return fresh instances of all built-in algorithms."""
    return [LUAlgorithm(), QRAlgorithm(), HRAlgorithm(), GRAlgorithm(), URVAlgorithm()]
