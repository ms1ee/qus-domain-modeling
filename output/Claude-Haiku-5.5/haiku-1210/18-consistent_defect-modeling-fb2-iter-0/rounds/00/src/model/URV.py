"""URV decomposition: A = U @ R @ V.T."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute A = U @ R @ V.T.

    U (m x m) and V (n x n) are orthogonal and R (m x n) is lower trapezoidal.
    Built from two Householder QR factorizations: A = Q1 R1, then R1.T = Q2 R2,
    giving A = Q1 R2.T Q2.T.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV_factorization requires a 2-D matrix")

    U, R1 = householder_reflection(A)
    V, R2 = householder_reflection(R1.T)
    R = R2.T
    return U, R, V
