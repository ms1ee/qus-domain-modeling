from dataclasses import dataclass

import numpy as np

from model.Gram_Schmidt import gram_schmidt
from model.Givens import givens_rotation
from model.HouseHold import householder_reflection
from model.LU import LU_factorization
from model.URV import URV_factorization


@dataclass
class DecompositionResult:
    algorithm_code: str
    name: str
    factor_labels: tuple
    factors: tuple
    verified: bool


class DecompositionAlgorithm:
    """Base class for matrix decomposition algorithms."""

    name = ""
    algorithm_code = ""
    factor_labels = ()
    tolerance = 1e-8

    def decompose(self, A):
        raise NotImplementedError

    def verify(self, A, factors):
        raise NotImplementedError

    def run(self, A):
        A = np.asarray(A, dtype=float)
        factors = tuple(np.asarray(f, dtype=float) for f in self.decompose(A))
        verified = bool(self.verify(A, factors))
        return DecompositionResult(
            algorithm_code=self.algorithm_code,
            name=self.name,
            factor_labels=tuple(self.factor_labels),
            factors=factors,
            verified=verified,
        )

    def _close(self, expected, actual, A):
        scale = max(1.0, float(np.max(np.abs(A)))) if A.size else 1.0
        atol = self.tolerance * scale * max(1, max(A.shape))
        return expected.shape == actual.shape and np.allclose(
            expected, actual, rtol=0.0, atol=atol)


class LUAlgorithm(DecompositionAlgorithm):
    name = "LU decomposition (partial pivoting)"
    algorithm_code = "LU"
    factor_labels = ("P", "L", "U")

    def decompose(self, A):
        L, U, P = LU_factorization(A)
        return P, L, U

    def verify(self, A, factors):
        P, L, U = factors
        return self._close(P @ A, L @ U, A)


class QRAlgorithm(DecompositionAlgorithm):
    name = "QR decomposition (Gram-Schmidt)"
    algorithm_code = "QR"
    factor_labels = ("Q", "R")

    def decompose(self, A):
        Q, R = gram_schmidt(A)
        return Q, R

    def verify(self, A, factors):
        Q, R = factors
        return self._close(A, Q @ R, A)


class HRAlgorithm(DecompositionAlgorithm):
    name = "Orthogonal reduction (Householder)"
    algorithm_code = "HR"
    factor_labels = ("Q", "R")

    def decompose(self, A):
        Q, R = householder_reflection(A)
        return Q, R

    def verify(self, A, factors):
        Q, R = factors
        return self._close(A, Q @ R, A)


class GRAlgorithm(DecompositionAlgorithm):
    name = "Orthogonal reduction (Givens)"
    algorithm_code = "GR"
    factor_labels = ("Q", "R")

    def decompose(self, A):
        Q, R = givens_rotation(A)
        return Q, R

    def verify(self, A, factors):
        Q, R = factors
        return self._close(A, Q @ R, A)


class URVAlgorithm(DecompositionAlgorithm):
    name = "URV decomposition"
    algorithm_code = "URV"
    factor_labels = ("U", "R", "V")

    def decompose(self, A):
        U, R, V = URV_factorization(A)
        return U, R, V

    def verify(self, A, factors):
        U, R, V = factors
        return self._close(A, U @ R @ V.T, A)


def default_algorithms():
    return [LUAlgorithm(), QRAlgorithm(), HRAlgorithm(), GRAlgorithm(), URVAlgorithm()]
