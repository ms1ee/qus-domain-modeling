"""Decomposition service: registry of available matrix decomposition algorithms."""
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
    """Result of one decomposition: algorithm name and its factor matrices."""
    algorithm_name: str
    factor_names: List[str] = field(default_factory=list)
    factors: List[np.ndarray] = field(default_factory=list)


class DecompositionAlgorithm:
    """Describes one registered algorithm."""

    def __init__(self, name, function, factor_names):
        self.name = name
        self.function = function
        self.factor_names = list(factor_names)

    def decompose(self, matrix):
        outputs = self.function(matrix)
        return DecompositionResult(
            algorithm_name=self.name,
            factor_names=list(self.factor_names),
            factors=[np.asarray(f, dtype=float) for f in outputs],
        )


class DecompositionService:
    """Provides decomposition algorithms by name. New algorithms can be
    registered with register() without changing existing interfaces."""

    def __init__(self):
        self._algorithms = {}
        self.register(DecompositionAlgorithm("LU", LU_factorization, ["L", "U", "P"]))
        self.register(DecompositionAlgorithm("QR", gram_schmidt, ["Q", "R"]))
        self.register(DecompositionAlgorithm("HR", householder_reflection, ["Q", "R"]))
        self.register(DecompositionAlgorithm("GR", givens_rotation, ["Q", "R"]))
        self.register(DecompositionAlgorithm("URV", URV_factorization, ["U", "R", "V"]))

    def register(self, algorithm):
        self._algorithms[algorithm.name.upper()] = algorithm

    @property
    def supported_algorithm_names(self):
        return list(self._algorithms.keys())

    def get_algorithm(self, name):
        key = str(name).strip().upper()
        if key not in self._algorithms:
            raise ValueError(
                f"unsupported algorithm '{name}'; choose from "
                + ", ".join(self.supported_algorithm_names)
            )
        return self._algorithms[key]

    def decompose(self, name, matrix):
        algorithm = self.get_algorithm(name)
        return algorithm.decompose(np.asarray(matrix, dtype=float))
