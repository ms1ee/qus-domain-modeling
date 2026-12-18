"""Base abstractions for decomposition algorithms and results."""

from dataclasses import dataclass, field

import numpy as np


@dataclass
class DecompositionResult:
    """Result of a decomposition: algorithm name and ordered factor matrices."""

    algorithmName: str
    factorNames: list = field(default_factory=list)
    factors: list = field(default_factory=list)


class DecompositionAlgorithm:
    """Base class for decomposition algorithms.

    Subclasses set `name`, `description`, `factorNames` and implement `_factorize`,
    which returns the factor matrices in the order given by `factorNames`.
    """

    name = ""
    description = ""
    factorNames = ()

    def decompose(self, A):
        matrix = np.asarray(A, dtype=float)
        if matrix.ndim != 2:
            raise ValueError("Input must be a 2-D matrix.")
        factors = self._factorize(matrix)
        return DecompositionResult(
            algorithmName=self.name,
            factorNames=list(self.factorNames),
            factors=[np.asarray(f, dtype=float) for f in factors],
        )

    def _factorize(self, A):
        raise NotImplementedError
