"""URV decomposition: A = U @ R @ V.T with orthogonal U and V and triangular R."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV factorization A = U @ R @ V.T.

    Method: Householder QR of A gives A = Q1 @ R1. A Householder QR of R1.T gives
    R1.T = Q2 @ R2, so R1 = R2.T @ Q2.T. Hence U = Q1, R = R2.T (lower
    triangular/trapezoidal) and V = Q2 are orthogonal/triangular factors with
    A = U @ R @ V.T.

    Returns (U, R, V).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("matrix must be two-dimensional")

    U, R1 = householder_reflection(A)
    V, R2 = householder_reflection(R1.T)
    R = R2.T
    R = np.array(R, dtype=float)
    return U, R, V
