"""Decomposition service: dispatches algorithm names to implementations."""

from dataclasses import dataclass, field

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization


@dataclass
class DecompositionResult:
    """Outcome of a decomposition run."""

    algorithmName: str
    succeeded: bool
    outputs: dict = field(default_factory=dict)
    message: str = ""


class DecompositionService:
    """Registry of decomposition algorithms.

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

    def register(self, name, func, output_names):
        self._algorithms[name.upper()] = (func, tuple(output_names))

    @property
    def supported_algorithms(self):
        return list(self._algorithms.keys())

    def run(self, name, A):
        key = str(name).upper()
        if key not in self._algorithms:
            raise ValueError(
                f"unsupported algorithm '{name}'; expected one of "
                f"{', '.join(self.supported_algorithms)}"
            )
        func, output_names = self._algorithms[key]
        results = func(np.asarray(A, dtype=float))
        outputs = dict(zip(output_names, results))
        return DecompositionResult(
            algorithmName=key, succeeded=True, outputs=outputs
        )
