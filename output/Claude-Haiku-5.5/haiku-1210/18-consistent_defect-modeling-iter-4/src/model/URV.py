"""URV decomposition: A = U @ R @ V.T with U and V orthogonal and R upper triangular."""

import numpy as np

from model.HouseHold import householder_qr


def URV_factorization(A):
    """Compute a URV factorization of A.

    The factorization is obtained in two Householder steps:
      1. LQ step: A.T = Q1 @ R1  =>  A = R1.T @ Q1.T   (V = Q1)
      2. QR step: R1.T = U @ R   =>  A = U @ R @ V.T
    Returns (U, R, V) with A = U @ R @ V.T, U (m x m) and V (n x n)
    orthogonal, R (m x n) upper triangular.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV_factorization expects a 2-D matrix")

    Q1, R1 = householder_qr(A.T)      # A.T = Q1 @ R1, Q1: n x n, R1: n x m
    L1 = R1.T                         # m x n, lower trapezoidal; A = L1 @ Q1.T
    U, R = householder_qr(L1)         # L1 = U @ R, U: m x m, R: m x n
    V = Q1
    R = np.triu(R)
    return U, R, V
