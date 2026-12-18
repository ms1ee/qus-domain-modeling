"""Decomposition service: registers algorithms and runs them on matrices."""

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Tuple

import numpy as np

from model.Givens import givens_rotation
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.LU import LU_factorization
from model.URV import URV_factorization
from utils.auxiliary import rank_of_matrix


@dataclass
class DecompositionAlgorithm:
    """A registered decomposition algorithm."""

    name: str
    description: str
    function: Callable[[np.ndarray], Tuple[np.ndarray, ...]]
    output_names: Tuple[str, ...]


@dataclass
class DecompositionResult:
    """Result of running a decomposition algorithm on a matrix."""

    algorithm_name: str
    rank: int
    matrices: Dict[str, np.ndarray] = field(default_factory=dict)


class DecompositionService:
    """Registry and dispatcher for matrix decomposition algorithms.

    New algorithms can be added with register() without changing existing interfaces.
    """

    def __init__(self):
        self._algorithms: Dict[str, DecompositionAlgorithm] = {}
        self.register("LU", "LU decomposition with partial pivoting",
                      LU_factorization, ("L", "U", "P"))
        self.register("QR", "QR decomposition based on Gram-Schmidt",
                      gram_schmidt, ("Q", "R"))
        self.register("HR", "Orthogonal reduction based on Householder reflections",
                      householder_reflection, ("Q", "R"))
        self.register("GR", "Orthogonal reduction based on Givens rotations",
                      givens_rotation, ("Q", "R"))
        self.register("URV", "URV decomposition (A = U R V^T)",
                      URV_factorization, ("U", "R", "V"))

    def register(self, name, description, function, output_names):
        key = name.upper()
        self._algorithms[key] = DecompositionAlgorithm(
            name=key,
            description=description,
            function=function,
            output_names=tuple(output_names),
        )

    @property
    def supported_algorithms(self) -> List[str]:
        return list(self._algorithms.keys())

    def get_algorithm(self, name) -> DecompositionAlgorithm:
        key = str(name).upper()
        if key not in self._algorithms:
            raise ValueError(
                f"Unsupported algorithm '{name}'. Supported: {', '.join(self.supported_algorithms)}."
            )
        return self._algorithms[key]

    def run(self, name, A) -> DecompositionResult:
        """Run the named algorithm on matrix A and return a DecompositionResult."""
        algorithm = self.get_algorithm(name)
        A = np.asarray(A, dtype=float)
        outputs = algorithm.function(A)
        if not isinstance(outputs, tuple):
            outputs = (outputs,)
        matrices = dict(zip(algorithm.output_names, outputs))
        return DecompositionResult(
            algorithm_name=algorithm.name,
            rank=rank_of_matrix(A),
            matrices=matrices,
        )
