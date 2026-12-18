"""Decomposition service: algorithm registry and result container."""

from dataclasses import dataclass, field
from typing import List, Tuple

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array


@dataclass
class DecompositionResult:
    """Result of a decomposition: labelled factor matrices and algorithm name."""
    algorithmName: str
    factors: List[Tuple[str, np.ndarray]] = field(default_factory=list)


class DecompositionAlgorithm:
    """Base class for decomposition algorithms."""

    name = ""
    description = ""

    def decompose(self, A) -> DecompositionResult:
        raise NotImplementedError


class LUDecomposition(DecompositionAlgorithm):
    name = "LU"
    description = "LU decomposition with partial pivoting (P A = L U)"

    def decompose(self, A) -> DecompositionResult:
        L, U, P = LU_factorization(A)
        return DecompositionResult(self.name, [("P", P), ("L", L), ("U", U)])


class QRDecomposition(DecompositionAlgorithm):
    name = "QR"
    description = "QR decomposition based on Gram-Schmidt (A = Q R)"

    def decompose(self, A) -> DecompositionResult:
        Q, R = gram_schmidt(A)
        return DecompositionResult(self.name, [("Q", Q), ("R", R)])


class HRDecomposition(DecompositionAlgorithm):
    name = "HR"
    description = "Orthogonal reduction based on Householder reflections (A = Q R)"

    def decompose(self, A) -> DecompositionResult:
        Q, R = householder_reflection(A)
        return DecompositionResult(self.name, [("Q", Q), ("R", R)])


class GRDecomposition(DecompositionAlgorithm):
    name = "GR"
    description = "Orthogonal reduction based on Givens rotations (A = Q R)"

    def decompose(self, A) -> DecompositionResult:
        Q, R = givens_rotation(A)
        return DecompositionResult(self.name, [("Q", Q), ("R", R)])


class URVDecomposition(DecompositionAlgorithm):
    name = "URV"
    description = "URV decomposition (A = U R V^T, R lower trapezoidal)"

    def decompose(self, A) -> DecompositionResult:
        U, R, V = URV_factorization(A)
        return DecompositionResult(self.name, [("U", U), ("R", R), ("V", V)])


class DecompositionService:
    """Registers decomposition algorithms and runs them on matrices."""

    def __init__(self):
        self._algorithms = {}
        for algorithm in (
            LUDecomposition(),
            QRDecomposition(),
            HRDecomposition(),
            GRDecomposition(),
            URVDecomposition(),
        ):
            self.register(algorithm)

    def register(self, algorithm: DecompositionAlgorithm) -> None:
        """Register an algorithm; existing invocation interfaces are unaffected."""
        self._algorithms[algorithm.name.upper()] = algorithm

    @property
    def supportedAlgorithmNames(self):
        return list(self._algorithms.keys())

    def decompose(self, model: str, A) -> DecompositionResult:
        key = str(model).strip().upper()
        if key not in self._algorithms:
            raise ValueError(
                f"unsupported algorithm '{model}'. "
                f"Supported: {', '.join(self.supportedAlgorithmNames)}"
            )
        return self._algorithms[key].decompose(np.asarray(A, dtype=float))

    def decompose_file(self, model: str, path: str):
        """Load a matrix file for the given model and decompose it."""
        A = load_array(path, model)
        return A, self.decompose(model, A)
