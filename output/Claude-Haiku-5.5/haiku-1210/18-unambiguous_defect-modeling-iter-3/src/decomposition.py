"""Registry of decomposition algorithms and the decomposition service."""
from dataclasses import dataclass
from typing import Callable, Dict, Tuple

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.auxiliary import rank_of_matrix


@dataclass(frozen=True)
class DecompositionAlgorithm:
    name: str
    code: str
    function: Callable
    factor_labels: Tuple[str, ...]


@dataclass
class DecompositionResult:
    algorithmCode: str
    rank: int
    factors: Tuple[Tuple[str, np.ndarray], ...]


ALGORITHMS: Dict[str, DecompositionAlgorithm] = {}


def register_algorithm(algorithm: DecompositionAlgorithm) -> None:
    """Register (or replace) a decomposition algorithm under its code."""
    ALGORITHMS[algorithm.code] = algorithm


def get_algorithm(code: str) -> DecompositionAlgorithm:
    if code not in ALGORITHMS:
        raise ValueError(
            f"unknown algorithm '{code}' (available: {', '.join(ALGORITHMS)})"
        )
    return ALGORITHMS[code]


def decompose(code: str, A) -> DecompositionResult:
    """Run the algorithm identified by `code` on matrix A."""
    algorithm = get_algorithm(code)
    matrix = np.asarray(A, dtype=float)
    outputs = algorithm.function(matrix)
    if len(outputs) != len(algorithm.factor_labels):
        raise RuntimeError(
            f"algorithm '{code}' returned {len(outputs)} factors, "
            f"expected {len(algorithm.factor_labels)}"
        )
    factors = tuple(
        (label, np.asarray(value, dtype=float))
        for label, value in zip(algorithm.factor_labels, outputs)
    )
    return DecompositionResult(
        algorithmCode=algorithm.code,
        rank=rank_of_matrix(matrix),
        factors=factors,
    )


register_algorithm(DecompositionAlgorithm(
    name="LU decomposition", code="LU",
    function=LU_factorization, factor_labels=("L", "U", "P"),
))
register_algorithm(DecompositionAlgorithm(
    name="QR decomposition (Gram-Schmidt)", code="QR",
    function=gram_schmidt, factor_labels=("Q", "R"),
))
register_algorithm(DecompositionAlgorithm(
    name="Orthogonal reduction (Householder)", code="HR",
    function=householder_reflection, factor_labels=("Q", "R"),
))
register_algorithm(DecompositionAlgorithm(
    name="Orthogonal reduction (Givens)", code="GR",
    function=givens_rotation, factor_labels=("Q", "R"),
))
register_algorithm(DecompositionAlgorithm(
    name="URV decomposition", code="URV",
    function=URV_factorization, factor_labels=("U", "R", "V"),
))
