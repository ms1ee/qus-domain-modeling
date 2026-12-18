"""URV decomposition: A = U @ R @ V.T with U, V orthogonal and R upper triangular."""
import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Return (U, R, V) with A = U @ R @ V.T.

    U is m x m orthogonal, R is m x n upper triangular, V is n x n orthogonal.
    Computed by two Householder QR steps:
      A^T = Q2 R2  =>  A = R2^T Q2^T = L Q2^T  (L = R2^T)
      L   = U R    =>  A = U R Q2^T
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")

    Q2, R2 = householder_reflection(A.T)  # Q2: n x n, R2: n x m
    L = R2.T.copy()                        # m x n, lower-trapezoidal
    U, R = householder_reflection(L)       # U: m x m, R: m x n upper triangular
    V = Q2
    return U, R, V
