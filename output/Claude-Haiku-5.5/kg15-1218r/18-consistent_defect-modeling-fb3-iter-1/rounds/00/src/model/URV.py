"""URV decomposition."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Return (U, R, V) with A = U @ R @ V.T.

    U (m x m) and V (n x n) are orthogonal and R (m x n) is upper triangular.
    The construction uses two Householder QR steps: first A = Q1 @ R1, then
    R1.T = Q2 @ R2, which gives A = Q1 @ L @ Q2.T with L = R2.T lower
    triangular. A reversal permutation J turns L into an upper triangular
    matrix: R = J L J, U = Q1 J, V = Q2 J.
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix.")

    Q1, R1 = householder_reflection(A)
    Q2, R2 = householder_reflection(R1.T)
    L = R2.T

    R = np.flip(L, axis=(0, 1)).copy()
    U = Q1[:, ::-1].copy()
    V = Q2[:, ::-1].copy()
    R = np.triu(R)
    return U, R, V
