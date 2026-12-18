"""Decomposition algorithms, results, and the service that dispatches to them."""

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.auxiliary import rank_of_matrix

VERIFY_TOL = 1e-8


class DecompositionResult:
    """Outcome of running one decomposition algorithm on a matrix."""

    def __init__(self, algorithmName, factorLabels, factors, isVerified, residual):
        self.algorithmName = algorithmName
        self.factorLabels = tuple(factorLabels)
        self.factors = tuple(factors)
        self.isVerified = bool(isVerified)
        self.residual = float(residual)

    def factor_items(self):
        return list(zip(self.factorLabels, self.factors))


class DecompositionAlgorithm:
    """Base class for decomposition algorithms.

    Subclasses set `name` and `factor_labels` and implement `decompose` and
    `reconstruct`. New algorithms can be added by registering a new subclass.
    """

    name = "BASE"
    factor_labels = ()

    def decompose(self, A):
        raise NotImplementedError

    def reconstruct(self, factors):
        raise NotImplementedError

    def run(self, A):
        A = np.asarray(A, dtype=float)
        factors = tuple(self.decompose(A))
        A_hat = self.reconstruct(factors)
        residual = np.linalg.norm(A - A_hat)
        scale = max(1.0, np.linalg.norm(A))
        verified = residual <= VERIFY_TOL * scale
        return DecompositionResult(self.name, self.factor_labels, factors,
                                   verified, residual)


class LUAlgorithm(DecompositionAlgorithm):
    name = "LU"
    factor_labels = ("L", "U", "P")

    def decompose(self, A):
        return LU_factorization(A)

    def reconstruct(self, factors):
        L, U, P = factors
        return P.T @ L @ U


class QRAlgorithm(DecompositionAlgorithm):
    name = "QR"
    factor_labels = ("Q", "R")

    def decompose(self, A):
        return gram_schmidt(A)

    def reconstruct(self, factors):
        Q, R = factors
        return Q @ R


class HRAlgorithm(DecompositionAlgorithm):
    name = "HR"
    factor_labels = ("Q", "R")

    def decompose(self, A):
        return householder_reflection(A)

    def reconstruct(self, factors):
        Q, R = factors
        return Q @ R


class GRAlgorithm(DecompositionAlgorithm):
    name = "GR"
    factor_labels = ("Q", "R")

    def decompose(self, A):
        return givens_rotation(A)

    def reconstruct(self, factors):
        Q, R = factors
        return Q @ R


class URVAlgorithm(DecompositionAlgorithm):
    name = "URV"
    factor_labels = ("U", "R", "V")

    def decompose(self, A):
        return URV_factorization(A)

    def reconstruct(self, factors):
        U, R, V = factors
        return U @ R @ V.T


class RankCalculator:
    """Computes matrix rank with a configurable tolerance."""

    def __init__(self, tolerance=1e-10):
        self.tolerance = tolerance

    def compute(self, A):
        return rank_of_matrix(A, self.tolerance)


class DecompositionService:
    """Registry-based dispatcher for decomposition algorithms."""

    def __init__(self, rank_calculator=None):
        self.algorithmRegistry = {}
        self.rankCalculator = rank_calculator or RankCalculator()
        for algorithm in (LUAlgorithm(), QRAlgorithm(), HRAlgorithm(),
                          GRAlgorithm(), URVAlgorithm()):
            self.register(algorithm)

    def register(self, algorithm):
        key = algorithm.name.upper()
        if key in self.algorithmRegistry:
            raise ValueError(f"algorithm '{key}' is already registered")
        self.algorithmRegistry[key] = algorithm

    def available_models(self):
        return list(self.algorithmRegistry.keys())

    def decompose(self, model, A):
        key = str(model).strip().upper()
        if key not in self.algorithmRegistry:
            raise ValueError(f"unknown model '{model}'")
        return self.algorithmRegistry[key].run(A)

    def rank(self, A):
        return self.rankCalculator.compute(A)
