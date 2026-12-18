"""URV decomposition: A = U @ R @ V.T with R lower trapezoidal."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute the URV factorization of A.

    Returns (U, R, V) such that A = U @ R @ V.T, where U (m x m) and
    V (n x n) are orthogonal and R (m x n) is lower trapezoidal.

    Method: Householder QR of A gives A = U1 T with T upper trapezoidal.
    Householder QR of T^T gives T^T = V1 S, so T = S^T V1^T. Hence
    R = S^T (lower trapezoidal), U = U1, V = V1.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix")

    U, T = householder_reflection(A)
    V, S = householder_reflection(T.T)
    R = S.T
    return U, R, V
