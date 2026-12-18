"""Registry of available decomposition algorithms.

To add a new algorithm, implement it in a module under model/ and add an
entry to ALGORITHMS. Existing entries and the command-line interface are
unaffected.
"""
from dataclasses import dataclass
from typing import Callable, Tuple

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization


@dataclass(frozen=True)
class DecompositionAlgorithm:
    """Describes a decomposition algorithm and its output factors."""

    name: str
    description: str
    run: Callable
    factors: Tuple[Tuple[str, str], ...]  # (factor label, role)


ALGORITHMS = {
    "LU": DecompositionAlgorithm(
        name="LU",
        description="LU decomposition with partial pivoting",
        run=LU_factorization,
        factors=(("L", "unit lower triangular"),
                 ("U", "upper triangular"),
                 ("P", "permutation, P @ A = L @ U")),
    ),
    "QR": DecompositionAlgorithm(
        name="QR",
        description="QR decomposition based on Gram-Schmidt",
        run=gram_schmidt,
        factors=(("Q", "orthonormal columns"),
                 ("R", "upper triangular, A = Q @ R")),
    ),
    "HR": DecompositionAlgorithm(
        name="HR",
        description="Orthogonal reduction based on Householder reflections",
        run=householder_reflection,
        factors=(("Q", "orthogonal, A = Q @ R"),
                 ("R", "upper triangular")),
    ),
    "GR": DecompositionAlgorithm(
        name="GR",
        description="Orthogonal reduction based on Givens rotations",
        run=givens_rotation,
        factors=(("Q", "orthogonal, A = Q @ R"),
                 ("R", "upper triangular")),
    ),
    "URV": DecompositionAlgorithm(
        name="URV",
        description="URV decomposition with column pivoting",
        run=URV_factorization,
        factors=(("U", "orthogonal"),
                 ("R", "upper triangular, rank-revealing"),
                 ("V", "permutation, A = U @ R @ V.T")),
    ),
}
