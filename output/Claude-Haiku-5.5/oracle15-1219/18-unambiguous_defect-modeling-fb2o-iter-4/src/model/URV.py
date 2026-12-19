import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """URV decomposition.

    Returns (U, R, V) with U (m x m) and V (n x n) orthogonal, R (m x n)
    lower triangular, such that A = U @ R @ V.T.

    Computed as: A = Q1 @ R1 (Householder QR), then R1.T = Q2 @ R2
    (Householder QR), giving R = R2.T, U = Q1, V = Q2.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix.")

    U, R1 = householder_reflection(A)
    V, R2 = householder_reflection(R1.T)
    R = R2.T.copy()
    return U, R, V
