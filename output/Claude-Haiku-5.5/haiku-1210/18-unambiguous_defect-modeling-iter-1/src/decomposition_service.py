"""Decomposition service: registry of algorithms and verified decomposition runs."""

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Tuple

import numpy as np

from model import Givens, Gram_Schmidt, HouseHold, LU, URV
from utils.auxiliary import rank_of_matrix


@dataclass
class DecompositionAlgorithm:
    algorithmCode: str
    fullName: str
    isVerified: bool = False


@dataclass
class DecompositionResult:
    algorithmCode: str
    isVerified: bool
    computedRank: int
    factors: Dict[str, np.ndarray] = field(default_factory=dict)


def _reconstruction_ok(expected, actual) -> bool:
    expected = np.asarray(expected, dtype=float)
    actual = np.asarray(actual, dtype=float)
    if expected.shape != actual.shape:
        return False
    if expected.size == 0:
        return True
    scale = max(1.0, float(np.max(np.abs(expected))))
    return bool(np.allclose(actual, expected, rtol=0.0, atol=1e-8 * scale))


def _verify_lu(A, factors):
    L, U, P = factors
    return _reconstruction_ok(P @ A, L @ U)


def _verify_qr(A, factors):
    Q, R = factors
    return _reconstruction_ok(A, Q @ R)


def _verify_urv(A, factors):
    U, R, V = factors
    return _reconstruction_ok(A, U @ R @ V.T)


@dataclass(frozen=True)
class _AlgorithmSpec:
    code: str
    full_name: str
    func: Callable
    factor_names: Tuple[str, ...]
    verifier: Callable


# Registry of algorithms. To add a new algorithm, append a spec here.
_ALGORITHMS = (
    _AlgorithmSpec("LU", "LU decomposition with partial pivoting",
                   LU.LU_factorization, ("L", "U", "P"), _verify_lu),
    _AlgorithmSpec("QR", "QR decomposition based on Gram-Schmidt",
                   Gram_Schmidt.gram_schmidt, ("Q", "R"), _verify_qr),
    _AlgorithmSpec("HR", "Orthogonal reduction based on Householder Reduction",
                   HouseHold.householder_reflection, ("Q", "R"), _verify_qr),
    _AlgorithmSpec("GR", "Orthogonal reduction based on Givens Reduction",
                   Givens.givens_rotation, ("Q", "R"), _verify_qr),
    _AlgorithmSpec("URV", "URV decomposition",
                   URV.URV_factorization, ("U", "R", "V"), _verify_urv),
)


class DecompositionService:
    serviceName = "MatrixDecompositionService"

    def __init__(self):
        self._specs: Dict[str, _AlgorithmSpec] = {spec.code: spec for spec in _ALGORITHMS}

    def algorithm_codes(self) -> List[str]:
        return list(self._specs.keys())

    def full_name(self, code: str) -> str:
        return self._get_spec(code).full_name

    def list_algorithms(self) -> List[DecompositionAlgorithm]:
        return [
            DecompositionAlgorithm(spec.code, spec.full_name, True)
            for spec in self._specs.values()
        ]

    def _get_spec(self, code: str) -> _AlgorithmSpec:
        key = str(code).upper()
        if key not in self._specs:
            raise ValueError(
                f"unknown algorithm '{code}'; expected one of {', '.join(self._specs)}"
            )
        return self._specs[key]

    def decompose(self, code: str, A) -> DecompositionResult:
        spec = self._get_spec(code)
        A = np.array(A, dtype=float)
        if A.ndim != 2:
            raise ValueError("matrix must be two-dimensional")
        outputs = spec.func(A)
        if not isinstance(outputs, tuple):
            outputs = (outputs,)
        factors = dict(zip(spec.factor_names, [np.asarray(o, dtype=float) for o in outputs]))
        verified = spec.verifier(A, outputs)
        rank = rank_of_matrix(A)
        return DecompositionResult(
            algorithmCode=spec.code,
            isVerified=verified,
            computedRank=rank,
            factors=factors,
        )
