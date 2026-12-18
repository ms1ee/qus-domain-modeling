"""Decomposition service: dispatches to algorithms and assembles results."""

from dataclasses import dataclass, field
from typing import List, Tuple

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.auxiliary import rank_of_matrix


@dataclass
class DecompositionAlgorithm:
    name: str
    code: str


@dataclass
class DecompositionResult:
    algorithm_code: str
    rank: int
    factors: List[Tuple[str, np.ndarray]] = field(default_factory=list)


ALGORITHMS = {
    "LU": ("LU decomposition", LU_factorization),
    "QR": ("QR decomposition (Gram-Schmidt)", gram_schmidt),
    "HR": ("Householder orthogonal reduction", householder_reflection),
    "GR": ("Givens orthogonal reduction", givens_rotation),
    "URV": ("URV decomposition", URV_factorization),
}

FACTOR_NAMES = {
    "LU": ("L", "U", "P"),
    "QR": ("Q", "R"),
    "HR": ("Q", "R"),
    "GR": ("Q", "R"),
    "URV": ("U", "R", "V"),
}


class DecompositionService:
    """Runs the requested decomposition algorithm on a matrix."""

    def __init__(self):
        self.supported_algorithm_codes = list(ALGORITHMS.keys())

    def get_algorithms(self):
        return [DecompositionAlgorithm(name=v[0], code=k) for k, v in ALGORITHMS.items()]

    def decompose(self, code, A):
        if code not in ALGORITHMS:
            raise ValueError(
                f"Unsupported algorithm '{code}'. Valid options: "
                f"{', '.join(self.supported_algorithm_codes)}."
            )
        A = np.asarray(A, dtype=float)
        _, func = ALGORITHMS[code]
        outputs = func(A)
        names = FACTOR_NAMES[code]
        factors = list(zip(names, outputs))
        rank = rank_of_matrix(A)
        return DecompositionResult(algorithm_code=code, rank=rank, factors=factors)
