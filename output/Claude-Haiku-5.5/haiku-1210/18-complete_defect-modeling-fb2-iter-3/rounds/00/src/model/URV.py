import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """
    URV decomposition: A = U @ R @ V.T

    U (m x m) and V (n x n) are orthogonal, R (m x n) is upper triangular.
    Computed by two Householder QR steps: QR of A.T gives a lower triangular
    factor of A, and QR of that factor gives the upper triangular R.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix")

    Q1, R1 = householder_reflection(A.T)   # A.T = Q1 @ R1
    L = R1.T                               # A = L @ Q1.T, L is m x n lower-trapezoidal
    U, R = householder_reflection(L)       # L = U @ R
    V = Q1                                 # A = U @ R @ V.T
    return U, R, V
