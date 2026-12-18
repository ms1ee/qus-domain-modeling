"""URV decomposition: A = U @ R @ V.T with R lower trapezoidal."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute the URV decomposition of A.

    Step 1: A = Q1 @ R1 (Householder QR, R1 upper trapezoidal).
    Step 2: R1.T = Q2 @ R2 (Householder QR of the transpose).
    Then A = Q1 @ R2.T @ Q2.T, so U = Q1, R = R2.T, V = Q2.

    Returns (U, R, V) with U (m x m) orthogonal, R (m x n) lower trapezoidal,
    V (n x n) orthogonal, and A = U @ R @ V.T.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")

    U, R1 = householder_reflection(A)
    V, R2 = householder_reflection(R1.T)
    R = R2.T
    return U, R, V
