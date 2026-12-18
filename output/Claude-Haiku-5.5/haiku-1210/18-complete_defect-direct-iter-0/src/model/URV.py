"""URV decomposition (ULV-form) computed with Householder QR factorizations."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV-type factorization A = U @ R @ V.T.

    Procedure:
      1. QR of A:            A = Q1 @ R1
      2. QR of the leading k rows of R1 transposed (k = min(m, n)):
                             R1[:k, :].T = Q2 @ R2
         so R1[:k, :] = R2.T @ Q2.T.

    Returns (U, R, V) where U has orthonormal columns (m x k), V is n x n orthogonal,
    and R is k x n lower trapezoidal (the ULV form of the URV decomposition),
    such that A = U @ R @ V.T.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")
    m, n = A.shape
    k = min(m, n)

    Q1, R1 = householder_reflection(A)
    U = Q1[:, :k].copy()
    B = R1[:k, :].copy()  # k x n

    Q2, R2 = householder_reflection(B.T)  # Q2: n x n, R2: n x k
    R = R2[:k, :].T.copy()  # k x n, lower trapezoidal
    V = Q2

    return U, R, V
