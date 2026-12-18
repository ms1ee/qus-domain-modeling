"""Decomposition service: dispatches matrix decompositions by algorithm name."""

from dataclasses import dataclass, field

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization


@dataclass
class DecompositionResult:
    algorithmName: str
    factors: list
    labels: list = field(default_factory=list)


class DecompositionService:
    """Registry of decomposition algorithms. New algorithms can be registered
    without changing the existing invocation interface."""

    def __init__(self):
        self._algorithms = {}
        self.register("LU", ("L", "U", "P"), LU_factorization)
        self.register("QR", ("Q", "R"), gram_schmidt)
        self.register("HR", ("Q", "R"), householder_reflection)
        self.register("GR", ("Q", "R"), givens_rotation)
        self.register("URV", ("U", "R", "V"), URV_factorization)

    @property
    def supportedAlgorithms(self):
        return list(self._algorithms.keys())

    def register(self, name, labels, func):
        self._algorithms[str(name).upper()] = (tuple(labels), func)

    def decompose(self, name, A):
        key = str(name).upper()
        if key not in self._algorithms:
            raise ValueError("unknown algorithm '{}'".format(name))
        labels, func = self._algorithms[key]
        matrix = np.asarray(A, dtype=float)
        if matrix.ndim != 2:
            raise ValueError("matrix must be two-dimensional")
        factors = func(matrix)
        return DecompositionResult(
            algorithmName=key,
            factors=[np.asarray(f, dtype=float) for f in factors],
            labels=list(labels),
        )
