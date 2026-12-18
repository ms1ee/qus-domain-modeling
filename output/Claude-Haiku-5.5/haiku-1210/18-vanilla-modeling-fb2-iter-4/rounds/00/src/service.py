"""Decomposition service: registers algorithms and dispatches requests."""

from dataclasses import dataclass, field
from typing import List, Tuple

import numpy as np

from model.algorithms import (
    DecompositionAlgorithm,
    LUDecomposition,
    QRDecomposition,
    HRDecomposition,
    GRDecomposition,
    URVDecomposition,
)


@dataclass
class DecompositionResult:
    algorithmName: str
    factorNames: Tuple[str, ...]
    factors: List[np.ndarray] = field(default_factory=list)


class DecompositionService:
    serviceName = "MatrixDecompositionService"

    def __init__(self):
        self._algorithms = {}
        for algorithm in (
            LUDecomposition(),
            QRDecomposition(),
            HRDecomposition(),
            GRDecomposition(),
            URVDecomposition(),
        ):
            self.register(algorithm)

    def register(self, algorithm: DecompositionAlgorithm) -> None:
        code = algorithm.code.upper()
        if code in self._algorithms:
            raise ValueError(f"algorithm '{code}' is already registered")
        self._algorithms[code] = algorithm

    def supported_models(self):
        return list(self._algorithms.keys())

    def is_supported(self, model) -> bool:
        return isinstance(model, str) and model.upper() in self._algorithms

    def decompose(self, model, A) -> DecompositionResult:
        key = model.upper() if isinstance(model, str) else ""
        if key not in self._algorithms:
            raise ValueError(
                f"unsupported model '{model}'; expected one of "
                f"{', '.join(self.supported_models())}"
            )
        algorithm = self._algorithms[key]
        factors = algorithm.decompose(A)
        return DecompositionResult(
            algorithmName=algorithm.name,
            factorNames=tuple(algorithm.factorNames),
            factors=[np.asarray(f, dtype=float) for f in factors],
        )
