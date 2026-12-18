"""URV decomposition: A = U @ R @ V.T."""

import numpy as np

from .HouseHold import householder_reflection


def URV_factorization(A):
    """Return (U, R, V) with A = U @ R @ V.T.

    U (m x m) and V (n x n) are orthogonal; R (m x n) is lower trapezoidal.
    Computed as A = Q1 R1 (Householder), then R1^T = Q2 R2 (Householder),
    giving R = R2^T, V = Q2.
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")
    U, R1 = householder_reflection(A)
    V, R2 = householder_reflection(R1.T)
    R = R2.T
    return U, R, V
