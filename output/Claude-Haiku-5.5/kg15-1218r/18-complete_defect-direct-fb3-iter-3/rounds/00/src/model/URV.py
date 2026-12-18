"""URV decomposition: A = U @ R @ V.T with R upper triangular."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute the URV factorization of A.

    Returns (U, R, V) with A = U @ R @ V.T, where U (m x m) and V (n x n)
    are orthogonal and R (m x n) is upper triangular.

    Method:
      1. A  = Q1 R1          (Householder QR)
      2. R1^T = Q2 R2        (Householder QR), so R1 = R2^T Q2^T
      3. L = R2^T (lower trapezoidal), L = Q3 R3   (Householder QR)
      Then A = (Q1 Q3) R3 Q2^T.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")

    Q1, R1 = householder_reflection(A)
    Q2, R2 = householder_reflection(R1.T)
    L = R2.T
    Q3, R3 = householder_reflection(L)

    U = Q1 @ Q3
    R = R3
    V = Q2
    return U, R, V
