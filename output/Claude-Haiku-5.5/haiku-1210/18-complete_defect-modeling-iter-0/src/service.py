"""Decomposition service: registry and dispatch of decomposition algorithms."""
from model.algorithms import (
    GRAlgorithm,
    HRAlgorithm,
    LUAlgorithm,
    QRAlgorithm,
    URVAlgorithm,
)


class DecompositionService:
    """Provides the available decomposition algorithms by name.

    New algorithms are added by registering a DecompositionAlgorithm
    subclass in ``_ALGORITHM_CLASSES``; existing invocation interfaces
    are not affected.
    """

    _ALGORITHM_CLASSES = [
        LUAlgorithm,
        QRAlgorithm,
        HRAlgorithm,
        GRAlgorithm,
        URVAlgorithm,
    ]

    def __init__(self):
        self._algorithms = {}
        for cls in self._ALGORITHM_CLASSES:
            instance = cls()
            self._algorithms[instance.name] = instance
        self.supportedAlgorithms = list(self._algorithms.keys())

    def get_algorithm(self, name):
        key = str(name).upper()
        if key not in self._algorithms:
            raise ValueError(
                f"Unknown algorithm '{name}'. Supported: {', '.join(self.supportedAlgorithms)}."
            )
        return self._algorithms[key]

    def decompose(self, name, matrix):
        """Run the named algorithm on matrix and return a DecompositionResult."""
        return self.get_algorithm(name).decompose(matrix)
