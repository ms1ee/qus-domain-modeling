"""URV decomposition: A = U @ R @ V.T."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV decomposition.

    Returns (U, R, V) with A = U @ R @ V.T, where U (m x m) and V (n x n)
    are orthogonal and R (m x n) has its nonzero entries confined to the
    leading rank-sized block (rank-revealing structure).

    Method: Householder QR of A gives A = Q1 @ R1 with R1 upper trapezoidal.
    A second Householder QR of R1.T gives R1.T = Q2 @ R2, so
    A = Q1 @ R2.T @ Q2.T. Hence U = Q1, R = R2.T, V = Q2.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV_factorization expects a 2-D matrix")

    U, R1 = householder_reflection(A)
    Q2, R2 = householder_reflection(R1.T)
    R = R2.T
    V = Q2
    return U, R, V
