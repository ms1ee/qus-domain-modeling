"""Decomposition service: algorithm registry and result production."""

from typing import Dict, List, Tuple

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils.matrixFromFile import load_array


class DecompositionResult:
    """Holds the factor matrices produced by a decomposition algorithm."""

    def __init__(self, algorithmName: str, factors: List[Tuple[str, np.ndarray]]):
        self.algorithmName = algorithmName
        self.factors = factors

    def get(self, label: str) -> np.ndarray:
        for name, matrix in self.factors:
            if name == label:
                return matrix
        raise KeyError(label)


class DecompositionAlgorithm:
    """Base class for decomposition algorithms."""

    name = ""

    def decompose(self, A) -> DecompositionResult:
        raise NotImplementedError


class LUDecomposition(DecompositionAlgorithm):
    name = "LU"

    def decompose(self, A) -> DecompositionResult:
        L, U, P = LU_factorization(A)
        return DecompositionResult(self.name, [("P", P), ("L", L), ("U", U)])


class QRDecomposition(DecompositionAlgorithm):
    name = "QR"

    def decompose(self, A) -> DecompositionResult:
        Q, R = gram_schmidt(A)
        return DecompositionResult(self.name, [("Q", Q), ("R", R)])


class HRDecomposition(DecompositionAlgorithm):
    name = "HR"

    def decompose(self, A) -> DecompositionResult:
        Q, R = householder_reflection(A)
        return DecompositionResult(self.name, [("Q", Q), ("R", R)])


class GRDecomposition(DecompositionAlgorithm):
    name = "GR"

    def decompose(self, A) -> DecompositionResult:
        Q, R = givens_rotation(A)
        return DecompositionResult(self.name, [("Q", Q), ("R", R)])


class URVDecomposition(DecompositionAlgorithm):
    name = "URV"

    def decompose(self, A) -> DecompositionResult:
        U, R, V = URV_factorization(A)
        return DecompositionResult(self.name, [("U", U), ("R", R), ("V", V)])


class DecompositionService:
    """Registry of decomposition algorithms; new algorithms can be registered without
    changing the existing invocation interface."""

    def __init__(self):
        self._algorithms: Dict[str, DecompositionAlgorithm] = {}
        for algorithm in (
            LUDecomposition(),
            QRDecomposition(),
            HRDecomposition(),
            GRDecomposition(),
            URVDecomposition(),
        ):
            self.register(algorithm)

    def register(self, algorithm: DecompositionAlgorithm) -> None:
        self._algorithms[algorithm.name.upper()] = algorithm

    @property
    def supportedAlgorithmCount(self) -> int:
        return len(self._algorithms)

    def supported_names(self) -> List[str]:
        return list(self._algorithms.keys())

    def decompose(self, model: str, A) -> DecompositionResult:
        key = str(model).upper()
        if key not in self._algorithms:
            raise ValueError(
                f"Unsupported model '{model}'. Supported models: {', '.join(self.supported_names())}."
            )
        return self._algorithms[key].decompose(A)

    def decompose_file(self, model: str, path: str):
        """Load a matrix file for the model and decompose it. Returns (A, result)."""
        A = load_array(path, model)
        return A, self.decompose(model, A)
