import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """
    URV decomposition: A = U @ R @ V.T
    U (m x m) and V (n x n) are orthogonal, R (m x n) is lower trapezoidal.
    Computed by QR of A, then QR of the transpose of the resulting triangular factor.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    U, R1 = householder_reflection(A)
    Q2, R2 = householder_reflection(R1.T)
    R = R2.T
    V = Q2
    return U, R, V
