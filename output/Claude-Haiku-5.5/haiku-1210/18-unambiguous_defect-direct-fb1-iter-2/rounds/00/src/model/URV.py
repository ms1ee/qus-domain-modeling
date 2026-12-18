import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """URV decomposition: A = U @ R @ V.T.

    U (m x m) and V (n x n) are orthogonal, and R (m x n) is lower triangular.
    Computed by a Householder QR of A followed by a Householder QR of R1^T.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("matrix must be two-dimensional")

    U, R1 = householder_reflection(A)          # A = U @ R1, R1 upper trapezoidal
    Q2, R2 = householder_reflection(R1.T)      # R1.T = Q2 @ R2
    R = R2.T                                   # R1 = R2.T @ Q2.T, R is lower triangular
    V = Q2
    return U, R, V
