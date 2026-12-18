"""URV decomposition: A = U @ R @ V.T with U and V orthogonal.

R is m x n and lower triangular (its leading n x n block is lower
triangular with zeros above the diagonal in the trailing rows).
The factorization is computed with two Householder QR passes:
    A = Q1 @ R1,   R1.T = Q2 @ R2   =>   A = Q1 @ R2.T @ Q2.T
"""
import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Return (U, R, V) with A = U @ R @ V.T."""
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV_factorization expects a 2-D matrix")

    U, R1 = householder_reflection(A)          # U: m x m, R1: m x n
    V, R2 = householder_reflection(R1.T)       # V: n x n, R2: n x m
    R = R2.T                                   # R: m x n
    return U, R, V
