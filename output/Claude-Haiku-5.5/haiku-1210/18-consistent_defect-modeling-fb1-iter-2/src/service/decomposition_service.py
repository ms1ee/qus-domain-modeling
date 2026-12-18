"""Dispatches decomposition requests to the algorithm implementations."""

from collections import OrderedDict

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization

_ALGORITHMS = OrderedDict([
    ("LU", (LU_factorization, ("L", "U", "P"))),
    ("QR", (gram_schmidt, ("Q", "R"))),
    ("HR", (householder_reflection, ("Q", "R"))),
    ("GR", (givens_rotation, ("Q", "R"))),
    ("URV", (URV_factorization, ("U", "R", "V"))),
])


class DecompositionService:
    """Selects a decomposition algorithm by name and runs it."""

    supported_models = tuple(_ALGORITHMS.keys())

    def decompose(self, model, A):
        """Run the algorithm named `model` on matrix A.

        Returns an ordered dict mapping factor labels to numpy arrays.
        """
        key = str(model).upper()
        if key not in _ALGORITHMS:
            raise ValueError(
                f"unsupported model '{model}'. Supported models: {', '.join(self.supported_models)}"
            )
        func, labels = _ALGORITHMS[key]
        factors = func(np.array(A, dtype=float))
        return OrderedDict(zip(labels, factors))
