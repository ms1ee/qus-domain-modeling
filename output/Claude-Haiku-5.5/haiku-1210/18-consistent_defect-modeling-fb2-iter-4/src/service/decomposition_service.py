"""Decomposition service: algorithm registry, input loading and result packaging."""

from dataclasses import dataclass, field
from typing import List

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array


@dataclass
class DecompositionResult:
    """Result of a decomposition: algorithm name and its factor matrices."""
    algorithmName: str
    factors: List[np.ndarray] = field(default_factory=list)
    factorNames: List[str] = field(default_factory=list)


class DecompositionAlgorithm:
    """Base class for decomposition algorithms."""

    name = ""
    factor_names = ()

    def decompose(self, A):
        """Return a list of factor matrices in the order given by factor_names."""
        raise NotImplementedError

    def run(self, A):
        factors = [np.asarray(f, dtype=float) for f in self.decompose(A)]
        return DecompositionResult(self.name, factors, list(self.factor_names))


class LUAlgorithm(DecompositionAlgorithm):
    name = "LU"
    factor_names = ("L", "U", "P")

    def decompose(self, A):
        L, U, P = LU_factorization(A)
        return [L, U, P]


class QRAlgorithm(DecompositionAlgorithm):
    name = "QR"
    factor_names = ("Q", "R")

    def decompose(self, A):
        Q, R = gram_schmidt(A)
        return [Q, R]


class HRAlgorithm(DecompositionAlgorithm):
    name = "HR"
    factor_names = ("Q", "R")

    def decompose(self, A):
        Q, R = householder_reflection(A)
        return [Q, R]


class GRAlgorithm(DecompositionAlgorithm):
    name = "GR"
    factor_names = ("Q", "R")

    def decompose(self, A):
        Q, R = givens_rotation(A)
        return [Q, R]


class URVAlgorithm(DecompositionAlgorithm):
    name = "URV"
    factor_names = ("U", "R", "V")

    def decompose(self, A):
        U, R, V = URV_factorization(A)
        return [U, R, V]


SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")


class DecompositionService:
    """Dispatches decomposition requests to the registered algorithms."""

    def __init__(self):
        algorithms = [LUAlgorithm(), QRAlgorithm(), HRAlgorithm(),
                      GRAlgorithm(), URVAlgorithm()]
        self._algorithms = {alg.name: alg for alg in algorithms}
        self.supportedModels = list(self._algorithms.keys())

    def register(self, algorithm):
        """Register an additional algorithm without changing existing interfaces."""
        self._algorithms[algorithm.name.upper()] = algorithm
        if algorithm.name.upper() not in self.supportedModels:
            self.supportedModels.append(algorithm.name.upper())

    def load_matrix(self, path, model):
        """Load the input matrix from a file for the given model."""
        return load_array(path, model.upper())

    def decompose(self, model, A):
        """Run the algorithm named by model on matrix A and return a DecompositionResult."""
        key = model.upper()
        if key not in self._algorithms:
            raise ValueError("unsupported model '{}'".format(model))
        return self._algorithms[key].run(A)
