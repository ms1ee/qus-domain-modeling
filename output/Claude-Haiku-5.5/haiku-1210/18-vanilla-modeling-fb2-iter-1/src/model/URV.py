"""URV decomposition: A = U @ R @ V.T."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Return (U, R, V) with A = U @ R @ V.T.

    U is m x m orthogonal, V is n x n orthogonal, and R is m x n with a
    lower-triangular structure (rank-revealing: zero rows at the bottom
    for rank-deficient matrices).

    Computed as: A = Q1 R1 (Householder QR), then R1.T = Q2 R2 (Householder QR),
    so R1 = R2.T @ Q2.T and hence U = Q1, R = R2.T, V = Q2.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("A must be a two-dimensional matrix")

    U, R1 = householder_reflection(A)
    V, R2 = householder_reflection(R1.T)
    R = R2.T.copy()
    return U, R, V
