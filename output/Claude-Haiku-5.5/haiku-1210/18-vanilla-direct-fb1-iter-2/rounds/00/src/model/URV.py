"""URV decomposition."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute the URV decomposition of A.

    Returns (U, R, V) with U (m x m) and V (n x n) orthogonal, R (m x n)
    lower trapezoidal, such that A = U @ R @ V.T.

    Construction: A = Q1 R1 (Householder), then R1^T = Q2 R2 (Householder),
    so R1 = R2^T Q2^T and A = Q1 R2^T Q2^T.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix")

    U, R1 = householder_reflection(A)
    V, R2 = householder_reflection(R1.T)
    R = R2.T
    return U, R, V
