"""URV decomposition built from two Householder QR factorizations."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute the URV factorization of A.

    Returns (U, R, V) such that A = U @ R @ V.T, where U (m x m) and
    V (n x n) are orthogonal and R (m x n) is lower-trapezoidal.

    Method: A = Q1 R1 (QR of A); then R1.T = Q2 R2 (QR of R1.T), giving
    A = Q1 (R2.T) Q2.T. Hence U = Q1, R = R2.T, V = Q2.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV_factorization expects a 2-D matrix")

    Q1, R1 = householder_reflection(A)
    Q2, R2 = householder_reflection(R1.T)
    U = Q1
    R = R2.T
    V = Q2
    return U, R, V
