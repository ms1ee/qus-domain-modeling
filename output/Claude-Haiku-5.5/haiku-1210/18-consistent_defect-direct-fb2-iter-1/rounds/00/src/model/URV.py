"""URV decomposition: A = U @ R @ V.T with U, V orthogonal and R upper triangular."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute A = U @ R @ V.T.

    The factorization is obtained by two Householder QR reductions:
    first A.T = Q2 @ R2 gives V = Q2 and L = R2.T (so A = L @ V.T), then
    L = Q3 @ R3 gives U = Q3 and R = R3 (upper triangular).

    Args:
        A: 2-D array-like of real numbers (m x n).

    Returns:
        (U, R, V): U is m x m orthogonal, R is m x n upper triangular,
        V is n x n orthogonal, with A = U @ R @ V.T.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix")

    Q2, R2 = householder_reflection(A.T)   # A.T = Q2 @ R2, Q2: n x n
    L = R2.T                               # A = L @ Q2.T, L: m x n
    U, R = householder_reflection(L)       # L = U @ R, U: m x m
    V = Q2
    R = np.triu(R)
    return U, R, V
