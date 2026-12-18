"""Registry and dispatch for matrix decomposition algorithms.

New algorithms can be added by registering them in ALGORITHM_REGISTRY
without changing the command-line interface.
"""

from dataclasses import dataclass, field
from typing import Callable, Dict

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization


@dataclass
class DecompositionResult:
    """Result of a decomposition run."""

    algorithm_name: str
    precision: int
    factors: Dict[str, np.ndarray] = field(default_factory=dict)


def _run_lu(A):
    L, U, P = LU_factorization(A)
    return {"L": L, "U": U, "P": P}


def _run_qr(A):
    Q, R = gram_schmidt(A)
    return {"Q": Q, "R": R}


def _run_hr(A):
    Q, R = householder_reflection(A)
    return {"Q": Q, "R": R}


def _run_gr(A):
    Q, R = givens_rotation(A)
    return {"Q": Q, "R": R}


def _run_urv(A):
    U, R, V = URV_factorization(A)
    return {"U": U, "R": R, "V": V}


ALGORITHM_REGISTRY: Dict[str, Callable[[np.ndarray], Dict[str, np.ndarray]]] = {
    "LU": _run_lu,
    "QR": _run_qr,
    "HR": _run_hr,
    "GR": _run_gr,
    "URV": _run_urv,
}

SUPPORTED_ALGORITHMS = list(ALGORITHM_REGISTRY.keys())


class DecompositionService:
    """Executes registered decomposition algorithms."""

    def __init__(self, precision: int = 6):
        self.precision = precision
        self.supported_algorithms = list(SUPPORTED_ALGORITHMS)

    def decompose(self, name: str, matrix) -> DecompositionResult:
        key = str(name).strip().upper()
        if key not in ALGORITHM_REGISTRY:
            raise ValueError(
                f"unsupported algorithm '{name}'; supported: "
                + ", ".join(SUPPORTED_ALGORITHMS)
            )
        A = np.asarray(matrix, dtype=float)
        factors = ALGORITHM_REGISTRY[key](A)
        return DecompositionResult(
            algorithm_name=key,
            precision=self.precision,
            factors=factors,
        )
