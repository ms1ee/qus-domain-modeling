"""Decomposition algorithm classes and result container."""
import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.auxiliary import rank_of_matrix


SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")


class DecompositionResult:
    """Result of a decomposition: algorithm name, rank, and named factors."""

    def __init__(self, algorithmName, rank, factors):
        self.algorithmName = algorithmName
        self.rank = int(rank)
        self.factors = dict(factors)  # ordered mapping label -> numpy.ndarray


class DecompositionAlgorithm:
    """Base class for decomposition algorithms."""

    name = ""
    description = ""

    def decompose(self, A):
        """Decompose matrix A and return a DecompositionResult."""
        raise NotImplementedError

    def _build_result(self, A, factors):
        A = np.asarray(A, dtype=float)
        return DecompositionResult(self.name, rank_of_matrix(A), factors)


class LUAlgorithm(DecompositionAlgorithm):
    name = "LU"
    description = "LU decomposition with partial pivoting (PA = LU)"

    def decompose(self, A):
        L, U, P = LU_factorization(A)
        return self._build_result(A, {"L": L, "U": U, "P": P})


class QRAlgorithm(DecompositionAlgorithm):
    name = "QR"
    description = "QR decomposition based on Gram-Schmidt orthogonalization (A = QR)"

    def decompose(self, A):
        Q, R = gram_schmidt(A)
        return self._build_result(A, {"Q": Q, "R": R})


class HRAlgorithm(DecompositionAlgorithm):
    name = "HR"
    description = "Orthogonal reduction based on Householder reflections (A = QR)"

    def decompose(self, A):
        Q, R = householder_reflection(A)
        return self._build_result(A, {"Q": Q, "R": R})


class GRAlgorithm(DecompositionAlgorithm):
    name = "GR"
    description = "Orthogonal reduction based on Givens rotations (A = QR)"

    def decompose(self, A):
        Q, R = givens_rotation(A)
        return self._build_result(A, {"Q": Q, "R": R})


class URVAlgorithm(DecompositionAlgorithm):
    name = "URV"
    description = "URV decomposition (A = U R V^T)"

    def decompose(self, A):
        U, R, V = URV_factorization(A)
        return self._build_result(A, {"U": U, "R": R, "V": V})
