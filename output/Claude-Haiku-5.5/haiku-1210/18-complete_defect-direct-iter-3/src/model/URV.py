"""URV decomposition: A = U R V^T with R lower/upper trapezoidal."""
import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute A = U @ R @ V.T.

    Method: Householder QR of A gives A = Q1 R1. Householder QR of R1^T gives
    R1^T = Q2 R2, hence A = Q1 R2^T Q2^T. Thus U = Q1, R = R2^T, V = Q2.
    U is m x m orthogonal, R is m x n (lower trapezoidal), V is n x n orthogonal.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("input must be a 2-D matrix")
    m, n = A.shape

    Q1, R1 = householder_reflection(A)           # Q1: m x m, R1: m x n
    Q2, R2 = householder_reflection(R1.T)        # Q2: n x n, R2: n x m
    R = R2.T                                     # m x n
    U = Q1
    V = Q2
    return U, R, V
