"""Decomposition service: registry of decomposition algorithms."""

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Tuple

import numpy as np

from .LU import LU_factorization
from .Gram_Schmidt import gram_schmidt
from .HouseHold import householder_reflection
from .Givens import givens_rotation
from .URV import URV_factorization


@dataclass
class DecompositionAlgorithm:
    """A registered decomposition algorithm."""
    name: str
    description: str
    function: Callable
    factorNames: Tuple[str, ...]


@dataclass
class DecompositionResult:
    """Result of a decomposition run."""
    algorithmName: str
    factors: List[np.ndarray] = field(default_factory=list)
    factorNames: Tuple[str, ...] = field(default_factory=tuple)


class DecompositionService:
    """Dispatches decomposition requests to registered algorithms.

    New algorithms can be added with `register` without changing the
    existing invocation interface.
    """

    def __init__(self):
        self._algorithms: Dict[str, DecompositionAlgorithm] = {}
        self._register_defaults()

    def _register_defaults(self):
        self.register(DecompositionAlgorithm(
            "LU", "LU decomposition with partial pivoting (P A = L U)",
            LU_factorization, ("L", "U", "P")))
        self.register(DecompositionAlgorithm(
            "QR", "QR decomposition based on Gram-Schmidt (A = Q R)",
            gram_schmidt, ("Q", "R")))
        self.register(DecompositionAlgorithm(
            "HR", "Orthogonal reduction based on Householder reflections (A = Q R)",
            householder_reflection, ("Q", "R")))
        self.register(DecompositionAlgorithm(
            "GR", "Orthogonal reduction based on Givens rotations (A = Q R)",
            givens_rotation, ("Q", "R")))
        self.register(DecompositionAlgorithm(
            "URV", "URV decomposition (A = U R V^T)",
            URV_factorization, ("U", "R", "V")))

    def register(self, algorithm: DecompositionAlgorithm):
        self._algorithms[algorithm.name.upper()] = algorithm

    @property
    def supportedAlgorithms(self) -> List[str]:
        return list(self._algorithms.keys())

    def get_algorithm(self, name: str) -> DecompositionAlgorithm:
        key = str(name).upper()
        if key not in self._algorithms:
            raise ValueError(
                f"Unsupported algorithm '{name}'. "
                f"Supported: {', '.join(self.supportedAlgorithms)}"
            )
        return self._algorithms[key]

    def decompose(self, name: str, A) -> DecompositionResult:
        algorithm = self.get_algorithm(name)
        outputs = algorithm.function(np.asarray(A, dtype=float))
        if not isinstance(outputs, tuple):
            outputs = (outputs,)
        return DecompositionResult(
            algorithmName=algorithm.name,
            factors=[np.asarray(f, dtype=float) for f in outputs],
            factorNames=algorithm.factorNames,
        )
