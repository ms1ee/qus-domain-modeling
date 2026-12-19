"""Decomposition service: registry of matrix decomposition algorithms."""
from dataclasses import dataclass, field

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization


@dataclass
class DecompositionAlgorithm:
    name: str
    description: str
    factorNames: list
    function: object


@dataclass
class DecompositionResult:
    algorithmName: str
    factorNames: list
    factors: dict = field(default_factory=dict)


class DecompositionService:
    """Registry and dispatcher for decomposition algorithms.

    New algorithms can be added with register() without changing existing
    invocation interfaces.
    """

    def __init__(self):
        self._algorithms = {}
        self.register(
            "LU", "LU decomposition with partial pivoting (P A = L U)",
            ["L", "U", "P"], LU_factorization,
        )
        self.register(
            "QR", "QR decomposition based on Gram-Schmidt",
            ["Q", "R"], gram_schmidt,
        )
        self.register(
            "HR", "Orthogonal reduction based on Householder reflections",
            ["Q", "R"], householder_reflection,
        )
        self.register(
            "GR", "Orthogonal reduction based on Givens rotations",
            ["Q", "R"], givens_rotation,
        )
        self.register(
            "URV", "URV decomposition (A = U R V^T)",
            ["U", "R", "V"], URV_factorization,
        )

    def register(self, name, description, factor_names, function):
        key = name.upper()
        self._algorithms[key] = DecompositionAlgorithm(
            key, description, list(factor_names), function
        )

    @property
    def registeredAlgorithmNames(self):
        return list(self._algorithms.keys())

    def describe(self, name):
        return self._algorithms[name.upper()].description

    def decompose(self, name, A):
        key = name.upper()
        if key not in self._algorithms:
            raise ValueError(f"unknown algorithm '{name}'")
        algorithm = self._algorithms[key]
        A = np.asarray(A, dtype=float)
        outputs = algorithm.function(A)
        factors = {fname: np.asarray(mat, dtype=float)
                   for fname, mat in zip(algorithm.factorNames, outputs)}
        return DecompositionResult(key, list(algorithm.factorNames), factors)
