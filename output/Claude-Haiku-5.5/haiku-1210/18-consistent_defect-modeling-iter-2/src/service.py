"""Decomposition service: registry of algorithms and dispatch."""

from dataclasses import dataclass
from typing import Callable, Dict, List, Tuple

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization


@dataclass
class DecompositionAlgorithm:
    """A registered decomposition algorithm."""

    name: str
    code: Callable
    output_labels: Tuple[str, ...]


class DecompositionService:
    """Dispatches decomposition requests to registered algorithms."""

    def __init__(self):
        self._algorithms: Dict[str, DecompositionAlgorithm] = {}
        self.register("LU", LU_factorization, ("L", "U", "P"))
        self.register("QR", gram_schmidt, ("Q", "R"))
        self.register("HR", householder_reflection, ("Q", "R"))
        self.register("GR", givens_rotation, ("Q", "R"))
        self.register("URV", URV_factorization, ("U", "R", "V"))

    def register(self, name: str, code: Callable, output_labels: Tuple[str, ...]) -> None:
        """Register a new algorithm under the given name (case-insensitive)."""
        key = name.upper()
        self._algorithms[key] = DecompositionAlgorithm(key, code, tuple(output_labels))

    def algorithm_names(self) -> List[str]:
        """Return the names of all registered algorithms."""
        return list(self._algorithms.keys())

    def has_algorithm(self, name: str) -> bool:
        return name.upper() in self._algorithms

    def decompose(self, name: str, A: np.ndarray) -> List[Tuple[str, np.ndarray]]:
        """Run the named algorithm on A.

        Returns a list of (label, matrix) pairs in the algorithm's output order.
        """
        key = name.upper()
        if key not in self._algorithms:
            raise ValueError(
                f"Unknown algorithm '{name}'. Valid algorithms: {', '.join(self.algorithm_names())}."
            )
        algorithm = self._algorithms[key]
        outputs = algorithm.code(A)
        if len(outputs) != len(algorithm.output_labels):
            raise RuntimeError(f"Algorithm {key} returned an unexpected number of outputs.")
        return [(label, np.asarray(mat, dtype=float)) for label, mat in zip(algorithm.output_labels, outputs)]
