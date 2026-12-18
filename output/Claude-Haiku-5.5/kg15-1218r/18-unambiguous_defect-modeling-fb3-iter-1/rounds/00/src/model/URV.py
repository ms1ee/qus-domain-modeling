"""URV decomposition: A = U @ R @ V.T."""

import numpy as np

from model.HouseHold import householder_reflection


def _as_2d_float(A):
    arr = np.asarray(A, dtype=float)
    if arr.ndim != 2:
        raise ValueError("Input must be a two-dimensional matrix.")
    return arr


def URV_factorization(A):
    """Compute A = U R V^T where U and V are orthogonal and R is triangular.

    Method: Householder QR of A gives A = Q1 R1. Then Householder QR of R1^T
    gives R1^T = Q2 R2, so R1 = R2^T Q2^T. Hence U = Q1, R = R2^T (lower
    triangular, m x n) and V = Q2.

    Returns:
        (U, R, V): U is m x m orthogonal, R is m x n triangular, V is n x n orthogonal.
    """
    A = _as_2d_float(A)
    U, R1 = householder_reflection(A)
    V, R2 = householder_reflection(R1.T)
    R = R2.T
    return U, R, V
