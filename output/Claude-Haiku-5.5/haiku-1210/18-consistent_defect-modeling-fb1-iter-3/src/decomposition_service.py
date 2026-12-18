"""Decomposition service: dispatches a model code to its algorithm.

New algorithms can be added by registering them in ALGORITHMS, which leaves
the command-line interface unchanged.
"""

import numpy as np

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization


def _run_lu(A):
    L, U, P = LU_factorization(A)
    return [("L", L), ("U", U), ("P", P)]


def _run_qr(A):
    Q, R = gram_schmidt(A)
    return [("Q", Q), ("R", R)]


def _run_hr(A):
    Q, R = householder_reflection(A)
    return [("Q", Q), ("R", R)]


def _run_gr(A):
    Q, R = givens_rotation(A)
    return [("Q", Q), ("R", R)]


def _run_urv(A):
    U, R, V = URV_factorization(A)
    return [("U", U), ("R", R), ("V", V)]


# code -> (algorithm name, runner returning [(factor_name, matrix), ...])
ALGORITHMS = {
    "LU": ("LU decomposition", _run_lu),
    "QR": ("QR decomposition based on Gram-Schmidt", _run_qr),
    "HR": ("Orthogonal reduction based on Householder Reduction", _run_hr),
    "GR": ("Orthogonal reduction based on Givens Reduction", _run_gr),
    "URV": ("URV decomposition", _run_urv),
}

ALGORITHM_CODES = tuple(ALGORITHMS.keys())


def algorithm_name(code):
    """Return the human-readable name of an algorithm code."""
    key = str(code).upper()
    if key not in ALGORITHMS:
        raise ValueError(
            f"unsupported model '{code}'; choose one of {', '.join(ALGORITHM_CODES)}"
        )
    return ALGORITHMS[key][0]


def decompose(code, A):
    """Run the algorithm identified by `code` on matrix A.

    Returns a list of (factor_name, numpy.ndarray) tuples in a fixed order.
    """
    key = str(code).upper()
    if key not in ALGORITHMS:
        raise ValueError(
            f"unsupported model '{code}'; choose one of {', '.join(ALGORITHM_CODES)}"
        )
    matrix = np.asarray(A, dtype=float)
    if matrix.ndim != 2:
        raise ValueError("input must be a two-dimensional matrix")
    _, runner = ALGORITHMS[key]
    return [(name, np.asarray(factor, dtype=float)) for name, factor in runner(matrix)]
