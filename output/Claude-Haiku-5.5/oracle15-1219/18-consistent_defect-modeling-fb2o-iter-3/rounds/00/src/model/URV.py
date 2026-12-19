"""URV decomposition: A = U @ R @ V.T with R lower trapezoidal."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute A = U @ R @ V.T.

    U (m x m) and V (n x n) are orthogonal and R (m x n) is lower trapezoidal.
    Computed as A = Q1 R1, then R1^T = Q2 R2, which gives R = R2^T.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix")
    Q1, R1 = householder_reflection(A)
    Q2, R2 = householder_reflection(R1.T)
    U = Q1
    R = R2.T
    V = Q2
    return U, R, V
