"""URV decomposition: A = U @ R @ V.T with U and V orthogonal."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV factorization A = U @ R @ V.T.

    The factorization is built from two Householder QR decompositions:
    first A = Q1 @ R1, then R1.T = Q2 @ R2, which gives
    A = Q1 @ R2.T @ Q2.T. Hence U = Q1, R = R2.T, V = Q2.

    Returns (U, R, V) with U of shape (m, m), R of shape (m, n),
    V of shape (n, n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix")

    U, R1 = householder_reflection(A)
    Q2, R2 = householder_reflection(R1.T)
    V = Q2
    R = R2.T
    return U, R, V
