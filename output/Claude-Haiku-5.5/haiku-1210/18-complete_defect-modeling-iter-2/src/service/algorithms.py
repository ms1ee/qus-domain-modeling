import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization


@dataclass
class DecompositionResult:
    algorithm_name: str
    computation_time_ms: int
    components: tuple = field(default_factory=tuple)  # tuple of (label, ndarray)


class DecompositionAlgorithm(ABC):
    """Base class for all decomposition algorithms."""

    name = ""
    description = ""
    component_labels = ()

    @abstractmethod
    def compute(self, A):
        """Return a tuple of matrices ordered as component_labels."""

    def run(self, A):
        M = np.array(A, dtype=float, copy=True)
        if M.ndim != 2:
            raise ValueError("input must be a two-dimensional matrix")
        start = time.perf_counter_ns()
        parts = self.compute(M)
        elapsed_ms = (time.perf_counter_ns() - start) // 1_000_000
        components = tuple(zip(self.component_labels, parts))
        return DecompositionResult(self.name, int(elapsed_ms), components)


class LUAlgorithm(DecompositionAlgorithm):
    name = "LU"
    description = "LU decomposition with partial pivoting (P @ A = L @ U)"
    component_labels = ("L", "U", "P")

    def compute(self, A):
        return LU_factorization(A)


class QRAlgorithm(DecompositionAlgorithm):
    name = "QR"
    description = "QR decomposition based on Gram-Schmidt (A = Q @ R)"
    component_labels = ("Q", "R")

    def compute(self, A):
        return gram_schmidt(A)


class HRAlgorithm(DecompositionAlgorithm):
    name = "HR"
    description = "Orthogonal reduction based on Householder reflections (A = Q @ R)"
    component_labels = ("Q", "R")

    def compute(self, A):
        return householder_reflection(A)


class GRAlgorithm(DecompositionAlgorithm):
    name = "GR"
    description = "Orthogonal reduction based on Givens rotations (A = Q @ R)"
    component_labels = ("Q", "R")

    def compute(self, A):
        return givens_rotation(A)


class URVAlgorithm(DecompositionAlgorithm):
    name = "URV"
    description = "URV decomposition (A = U @ R @ V.T)"
    component_labels = ("U", "R", "V")

    def compute(self, A):
        return URV_factorization(A)
