from dataclasses import dataclass, field
from typing import Callable, List

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization


SUPPORTED_ALGORITHMS = ("LU", "QR", "HR", "GR", "URV")


@dataclass
class DecompositionResult:
    """Result of one decomposition: algorithm name plus ordered factor matrices."""
    algorithmName: str
    factors: List[np.ndarray] = field(default_factory=list)
    factorNames: List[str] = field(default_factory=list)


class DecompositionAlgorithm:
    """A registered decomposition algorithm.

    `function` receives the input matrix and returns a tuple of factor matrices
    in the order described by `factor_names`.
    """

    def __init__(self, name: str, factor_names: List[str], function: Callable):
        self.name = name
        self.factor_names = list(factor_names)
        self.function = function

    def run(self, A: np.ndarray) -> DecompositionResult:
        factors = self.function(A)
        return DecompositionResult(
            algorithmName=self.name,
            factors=[np.asarray(f, dtype=float) for f in factors],
            factorNames=list(self.factor_names),
        )


class DecompositionService:
    """Registry and dispatcher for matrix decomposition algorithms.

    New algorithms can be added with `register` without changing the
    command-line interface.
    """

    def __init__(self):
        self._algorithms = {}
        self._register_defaults()

    def _register_defaults(self):
        self.register(DecompositionAlgorithm("LU", ["L", "U", "P"], LU_factorization))
        self.register(DecompositionAlgorithm("QR", ["Q", "R"], gram_schmidt))
        self.register(DecompositionAlgorithm("HR", ["Q", "R"], householder_reflection))
        self.register(DecompositionAlgorithm("GR", ["Q", "R"], givens_rotation))
        self.register(DecompositionAlgorithm("URV", ["U", "R", "V"], URV_factorization))

    @property
    def supportedAlgorithmNames(self) -> List[str]:
        return list(self._algorithms.keys())

    def register(self, algorithm: DecompositionAlgorithm) -> None:
        self._algorithms[algorithm.name.upper()] = algorithm

    def decompose(self, name: str, A: np.ndarray) -> DecompositionResult:
        key = str(name).upper()
        if key not in self._algorithms:
            raise ValueError(
                f"unsupported algorithm '{name}'; supported: "
                + ", ".join(self.supportedAlgorithmNames)
            )
        return self._algorithms[key].run(np.asarray(A, dtype=float))
