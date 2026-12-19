"""Decomposition algorithms and the service that dispatches to them."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List

import numpy as np

from model.Gram_Schmidt import gram_schmidt
from model.Givens import givens_rotation
from model.HouseHold import householder_reflection
from model.LU import LU_factorization
from model.URV import URV_factorization


@dataclass
class DecompositionResult:
    algorithm_name: str
    factor_names: List[str] = field(default_factory=list)
    factors: List[np.ndarray] = field(default_factory=list)


class DecompositionAlgorithm(ABC):
    """Base class for all decomposition algorithms."""

    name = ""
    factor_names = ()

    @abstractmethod
    def compute(self, A):
        """Return the tuple of factor matrices for A."""

    def decompose(self, A):
        A = np.array(A, dtype=float)
        factors = [np.asarray(F, dtype=float) for F in self.compute(A)]
        return DecompositionResult(self.name, list(self.factor_names), factors)


class LUAlgorithm(DecompositionAlgorithm):
    name = "LU"
    factor_names = ("L", "U", "P")

    def compute(self, A):
        L, U, P = LU_factorization(A)
        return L, U, P


class QRAlgorithm(DecompositionAlgorithm):
    name = "QR"
    factor_names = ("Q", "R")

    def compute(self, A):
        Q, R = gram_schmidt(A)
        return Q, R


class HRAlgorithm(DecompositionAlgorithm):
    name = "HR"
    factor_names = ("Q", "R")

    def compute(self, A):
        Q, R = householder_reflection(A)
        return Q, R


class GRAlgorithm(DecompositionAlgorithm):
    name = "GR"
    factor_names = ("Q", "R")

    def compute(self, A):
        Q, R = givens_rotation(A)
        return Q, R


class URVAlgorithm(DecompositionAlgorithm):
    name = "URV"
    factor_names = ("U", "R", "V")

    def compute(self, A):
        U, R, V = URV_factorization(A)
        return U, R, V


class DecompositionService:
    """Holds registered algorithms and dispatches decomposition requests."""

    def __init__(self):
        self._algorithms = {}

    @classmethod
    def default(cls):
        service = cls()
        for algorithm in (
            LUAlgorithm(),
            QRAlgorithm(),
            HRAlgorithm(),
            GRAlgorithm(),
            URVAlgorithm(),
        ):
            service.register(algorithm)
        return service

    def register(self, algorithm):
        key = algorithm.name.upper()
        if key in self._algorithms:
            raise ValueError(f"algorithm '{key}' is already registered")
        self._algorithms[key] = algorithm

    def registered_names(self):
        return list(self._algorithms.keys())

    def get(self, name):
        key = str(name).upper()
        if key not in self._algorithms:
            raise ValueError(
                f"unknown algorithm '{name}'; expected one of "
                + ", ".join(self.registered_names())
            )
        return self._algorithms[key]

    def run(self, name, A):
        return self.get(name).decompose(A)
