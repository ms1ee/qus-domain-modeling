"""Decomposition service: registers algorithms and runs them on matrices."""

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.auxiliary import rank_of_matrix


class DecompositionAlgorithm:
    """Describes a registered decomposition algorithm."""

    def __init__(self, name, function, factor_names):
        self.name = name
        self.function = function
        self.factor_names = tuple(factor_names)

    def decompose(self, A):
        return self.function(A)


class DecompositionResult:
    """Holds the factors produced by a decomposition and the computed rank."""

    def __init__(self, algorithm_name, factor_names, factors, computed_rank):
        self.algorithm_name = algorithm_name
        self.factor_names = tuple(factor_names)
        self.factors = tuple(factors)
        self.computed_rank = computed_rank

    def items(self):
        """Yield (factor_name, matrix) pairs."""
        return zip(self.factor_names, self.factors)


class DecompositionService:
    """Registry and runner for matrix decomposition algorithms."""

    def __init__(self):
        self.service_name = "MatrixDecompositionService"
        self._algorithms = {}
        self.register("LU", LU_factorization, ("L", "U", "P"))
        self.register("QR", gram_schmidt, ("Q", "R"))
        self.register("HR", householder_reflection, ("Q", "R"))
        self.register("GR", givens_rotation, ("Q", "R"))
        self.register("URV", URV_factorization, ("U", "R", "V"))

    def register(self, name, function, factor_names):
        """Register a decomposition algorithm under the given name."""
        key = name.upper()
        self._algorithms[key] = DecompositionAlgorithm(key, function, factor_names)

    def supported_models(self):
        return tuple(self._algorithms.keys())

    def is_supported(self, model):
        return model is not None and model.upper() in self._algorithms

    def decompose(self, model, A):
        """Run the algorithm named by model on matrix A and return a DecompositionResult."""
        key = model.upper() if model else ""
        if key not in self._algorithms:
            raise ValueError(
                f"unsupported model '{model}'; expected one of {', '.join(self.supported_models())}"
            )
        algorithm = self._algorithms[key]
        A = np.asarray(A, dtype=float)
        factors = algorithm.decompose(A)
        rank = rank_of_matrix(A)
        return DecompositionResult(algorithm.name, algorithm.factor_names, factors, rank)
