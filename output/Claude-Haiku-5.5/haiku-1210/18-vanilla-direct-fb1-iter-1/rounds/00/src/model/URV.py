"""URV decomposition: A = U @ R @ V.T."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV factorization A = U @ R @ V.T.

    Two successive orthogonal reductions are used:
      1. A = U1 @ R1 (Householder QR)
      2. R1.T = Q2 @ R2 (Householder QR)
    which gives R1 = R2.T @ Q2.T, hence U = U1, R = R2.T, V = Q2.
    Returns (U, R, V) with U (m x m) and V (n x n) orthogonal and
    R (m x n) lower-trapezoidal.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("input must be a 2-D matrix")

    U, R1 = householder_reflection(A)
    Q2, R2 = householder_reflection(R1.T)
    R = R2.T
    V = Q2
    return U, R, V
