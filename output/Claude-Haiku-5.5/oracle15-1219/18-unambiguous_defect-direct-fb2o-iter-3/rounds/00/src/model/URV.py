"""URV decomposition: A = U @ R @ V.T with R upper triangular."""

import numpy as np

from .HouseHold import householder_reflection


def _flip(M):
    """Reverse both the row and column order of M."""
    return M[::-1, ::-1]


def URV_factorization(A):
    """Compute the URV decomposition A = U @ R @ V.T.

    U (m x m) and V (n x n) are orthogonal, and R (m x n) is upper
    triangular (upper trapezoidal). The computation uses a Householder QR
    factorization of A followed by a Householder-based RQ factorization
    of the resulting upper trapezoidal factor.

    Returns (U, R, V).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV_factorization expects a 2-D matrix")

    # Step 1: A = Q1 @ R1 (R1 upper trapezoidal, m x n).
    U, R1 = householder_reflection(A)

    # Step 2: RQ factorization of R1 via QR of the doubly flipped transpose.
    # K = J R1^T J = Qk @ Rk  =>  R1 = (J Rk^T J) (J Qk)^T
    K = _flip(R1.T)
    Qk, Rk = householder_reflection(K)
    R = _flip(Rk.T)
    V = _flip(Qk)

    R = np.triu(R)
    return U, R, V
