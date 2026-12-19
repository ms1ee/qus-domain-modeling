"""Decomposition service: dispatches a model name to its algorithm."""

from dataclasses import dataclass, field
from typing import List

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization


@dataclass
class DecompositionResult:
    algorithm_name: str
    factor_names: List[str] = field(default_factory=list)
    factors: List[np.ndarray] = field(default_factory=list)


class DecompositionAlgorithm:
    """Base description of a decomposition algorithm."""

    name = ""
    description = ""
    factor_names: tuple = ()

    def decompose(self, A):
        raise NotImplementedError

    def run(self, A):
        factors = self.decompose(A)
        return DecompositionResult(self.name, list(self.factor_names), list(factors))


class LUAlgorithm(DecompositionAlgorithm):
    name = "LU"
    description = "LU decomposition with partial pivoting (P A = L U)"
    factor_names = ("L", "U", "P")

    def decompose(self, A):
        return LU_factorization(A)


class QRAlgorithm(DecompositionAlgorithm):
    name = "QR"
    description = "QR decomposition based on Gram-Schmidt"
    factor_names = ("Q", "R")

    def decompose(self, A):
        return gram_schmidt(A)


class HRAlgorithm(DecompositionAlgorithm):
    name = "HR"
    description = "Orthogonal reduction based on Householder reduction"
    factor_names = ("Q", "R")

    def decompose(self, A):
        return householder_reflection(A)


class GRAlgorithm(DecompositionAlgorithm):
    name = "GR"
    description = "Orthogonal reduction based on Givens reduction"
    factor_names = ("Q", "R")

    def decompose(self, A):
        return givens_rotation(A)


class URVAlgorithm(DecompositionAlgorithm):
    name = "URV"
    description = "URV decomposition (A = U R V^T)"
    factor_names = ("U", "R", "V")

    def decompose(self, A):
        return URV_factorization(A)


class DecompositionService:
    """Registry of decomposition algorithms; new algorithms can be added here."""

    def __init__(self):
        algorithms = [
            LUAlgorithm(),
            QRAlgorithm(),
            HRAlgorithm(),
            GRAlgorithm(),
            URVAlgorithm(),
        ]
        self._algorithms = {alg.name: alg for alg in algorithms}

    @property
    def supported_algorithms(self) -> List[str]:
        return list(self._algorithms.keys())

    def get_algorithm(self, name: str) -> DecompositionAlgorithm:
        key = name.upper()
        if key not in self._algorithms:
            raise ValueError(
                "Unsupported algorithm '%s'. Supported algorithms: %s"
                % (name, ", ".join(self.supported_algorithms))
            )
        return self._algorithms[key]

    def decompose(self, name: str, A) -> DecompositionResult:
        return self.get_algorithm(name).run(A)
