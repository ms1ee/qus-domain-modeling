"""URV decomposition: A = U @ R @ V.T with R lower triangular."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute A = U @ R @ V.T.

    Construction:
        A = Q1 R1           (Householder QR of A)
        R1^T = Q2 R2        (Householder QR of R1^T)
    so that A = Q1 (R2^T) Q2^T, giving U = Q1, R = R2^T (lower triangular
    in its leading block), V = Q2.

    Returns
    -------
    (U, R, V) : U is m x m orthogonal, R is m x n, V is n x n orthogonal.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV_factorization requires a 2-D matrix")

    U, R1 = householder_reflection(A)          # U: m x m, R1: m x n
    V, R2 = householder_reflection(R1.T)       # V: n x n, R2: n x m
    R = R2.T                                   # R: m x n
    R = np.tril(R)
    return U, R, V
