"""Decomposition service: registry and dispatch of decomposition algorithms."""

from service.algorithms import default_algorithms
from service.base import DecompositionAlgorithm, DecompositionResult


class DecompositionService:
    """Manages registered decomposition algorithms and runs them by name.

    New algorithms can be added with `register` without changing the
    existing invocation interface.
    """

    def __init__(self, algorithms=None):
        self._algorithms = {}
        for algorithm in (algorithms if algorithms is not None else default_algorithms()):
            self.register(algorithm)

    @property
    def registeredAlgorithmNames(self):
        return list(self._algorithms.keys())

    def register(self, algorithm):
        if not isinstance(algorithm, DecompositionAlgorithm):
            raise TypeError("algorithm must be a DecompositionAlgorithm instance")
        key = algorithm.name.strip().upper()
        if not key:
            raise ValueError("algorithm must have a name")
        if key in self._algorithms:
            raise ValueError(f"algorithm '{key}' is already registered")
        self._algorithms[key] = algorithm

    def get(self, name):
        key = str(name).strip().upper()
        if key not in self._algorithms:
            raise ValueError(
                f"unknown algorithm '{name}'; available: {', '.join(self.registeredAlgorithmNames)}"
            )
        return self._algorithms[key]

    def run(self, name, A) -> DecompositionResult:
        return self.get(name).decompose(A)
