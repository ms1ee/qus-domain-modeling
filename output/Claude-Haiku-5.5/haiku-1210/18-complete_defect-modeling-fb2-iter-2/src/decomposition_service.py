"""Registry and dispatch of matrix decomposition algorithms."""

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization


class DecompositionService:
    """Registers decomposition algorithms and runs them by name.

    Each registered entry maps a model name to (function, factor labels).
    New algorithms can be added with register() without changing the
    existing invocation interface.
    """

    def __init__(self):
        self._algorithms = {}
        self.register("LU", LU_factorization, ("L", "U", "P"))
        self.register("QR", gram_schmidt, ("Q", "R"))
        self.register("HR", householder_reflection, ("Q", "R"))
        self.register("GR", givens_rotation, ("Q", "R"))
        self.register("URV", URV_factorization, ("U", "R", "V"))

    def register(self, name, func, factor_labels):
        key = name.upper()
        self._algorithms[key] = (func, tuple(factor_labels))

    @property
    def registered_algorithm_names(self):
        return list(self._algorithms.keys())

    def decompose(self, name, A):
        """Run algorithm `name` on matrix A.

        Returns a list of (label, matrix) tuples in the algorithm's factor order.
        """
        key = name.upper()
        if key not in self._algorithms:
            raise ValueError(
                f"unknown algorithm '{name}'; available: "
                f"{', '.join(self.registered_algorithm_names)}"
            )
        func, labels = self._algorithms[key]
        factors = func(A)
        return list(zip(labels, factors))
