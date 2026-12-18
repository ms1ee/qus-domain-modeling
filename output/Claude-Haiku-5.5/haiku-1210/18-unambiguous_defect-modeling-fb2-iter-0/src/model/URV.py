"""URV decomposition: A = U @ R @ V.T with R upper triangular."""

import numpy as np

from .HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV factorization A = U @ R @ V.T.

    U (m x m) and V (n x n) are orthogonal and R (m x n) is upper triangular.
    Obtained by two Householder QR steps: A.T = Q1 @ R1 gives A = B @ Q1.T with
    B = R1.T, and then B = U @ R gives A = U @ R @ Q1.T, so V = Q1.
    """
    A = np.asarray(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix")
    Q1, R1 = householder_reflection(A.T)
    B = R1.T
    U, R = householder_reflection(B)
    V = Q1
    return U, R, V
