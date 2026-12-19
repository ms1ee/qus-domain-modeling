"""URV decomposition: A = U @ R @ V.T."""
import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Return (U, R, V) with A = U @ R @ V.T.

    U is m x m orthogonal, V is n x n orthogonal, and R is m x n
    (lower triangular/trapezoidal).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    # A = Q1 R1
    U, R1 = householder_reflection(A)
    # R1^T = Q2 R2  =>  R1 = R2^T Q2^T
    Q2, R2 = householder_reflection(R1.T)
    R = R2.T
    V = Q2
    return U, R, V
