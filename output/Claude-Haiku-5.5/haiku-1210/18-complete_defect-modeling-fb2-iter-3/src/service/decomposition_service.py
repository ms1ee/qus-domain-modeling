import numpy as np

from service.algorithms import default_algorithms


class DecompositionService:
    """Registry and dispatcher for matrix decomposition algorithms."""

    def __init__(self, algorithms=None):
        self._algorithms = {}
        for algorithm in (algorithms if algorithms is not None else default_algorithms()):
            self.register(algorithm)

    def register(self, algorithm):
        """Register a new algorithm; existing invocation interfaces are unaffected."""
        code = str(algorithm.algorithm_code).strip().upper()
        if not code:
            raise ValueError("algorithm must define a non-empty algorithm_code")
        if code in self._algorithms:
            raise ValueError("algorithm '%s' is already registered" % code)
        self._algorithms[code] = algorithm

    @property
    def supported_algorithm_codes(self):
        return list(self._algorithms.keys())

    def get_algorithm(self, code):
        key = str(code).strip().upper()
        if key not in self._algorithms:
            raise ValueError("unsupported algorithm '%s'" % code)
        return self._algorithms[key]

    def decompose(self, code, A):
        """Run the algorithm identified by code on matrix A."""
        algorithm = self.get_algorithm(code)
        return algorithm.run(np.asarray(A, dtype=float))
