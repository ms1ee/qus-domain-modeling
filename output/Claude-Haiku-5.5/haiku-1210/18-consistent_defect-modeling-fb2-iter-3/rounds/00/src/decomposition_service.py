"""Decomposition service: algorithm registry, algorithm wrappers and results."""
import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.auxiliary import RankCalculator


class DecompositionResult:
    """Result of a decomposition run."""

    def __init__(self, algorithmName, rank, factors):
        self.algorithmName = algorithmName
        self.rank = int(rank)
        self.factors = dict(factors)  # ordered mapping: factor name -> numpy.ndarray


class DecompositionAlgorithm:
    """Base class for decomposition algorithms."""

    def __init__(self, name):
        self.name = name

    def decompose(self, A):
        """Return an ordered dict of factor name -> numpy.ndarray."""
        raise NotImplementedError


class LUDecomposition(DecompositionAlgorithm):
    def __init__(self):
        super().__init__("LU")

    def decompose(self, A):
        L, U, P = LU_factorization(A)
        return {"P": P, "L": L, "U": U}


class QRDecomposition(DecompositionAlgorithm):
    def __init__(self):
        super().__init__("QR")

    def decompose(self, A):
        Q, R = gram_schmidt(A)
        return {"Q": Q, "R": R}


class HRDecomposition(DecompositionAlgorithm):
    def __init__(self):
        super().__init__("HR")

    def decompose(self, A):
        Q, R = householder_reflection(A)
        return {"Q": Q, "R": R}


class GRDecomposition(DecompositionAlgorithm):
    def __init__(self):
        super().__init__("GR")

    def decompose(self, A):
        Q, R = givens_rotation(A)
        return {"Q": Q, "R": R}


class URVDecomposition(DecompositionAlgorithm):
    def __init__(self):
        super().__init__("URV")

    def decompose(self, A):
        U, R, V = URV_factorization(A)
        return {"U": U, "R": R, "V": V}


class DecompositionService:
    """Selects a decomposition algorithm by name and runs it."""

    def __init__(self, rankCalculator=None):
        self.rankCalculator = rankCalculator if rankCalculator is not None else RankCalculator()
        self._algorithms = {}
        for algorithm in (LUDecomposition(), QRDecomposition(), HRDecomposition(),
                          GRDecomposition(), URVDecomposition()):
            self.register(algorithm)

    def register(self, algorithm):
        """Register an algorithm; new algorithms do not change existing interfaces."""
        self._algorithms[algorithm.name.upper()] = algorithm

    def available_models(self):
        return list(self._algorithms.keys())

    def decompose(self, model, A):
        key = str(model).strip().upper()
        if key not in self._algorithms:
            raise ValueError(
                f"unsupported model '{model}'. Available: {', '.join(self.available_models())}"
            )
        algorithm = self._algorithms[key]
        A = np.asarray(A, dtype=float)
        factors = algorithm.decompose(A)
        rank = self.rankCalculator.compute(A)
        return DecompositionResult(algorithm.name, rank, factors)
