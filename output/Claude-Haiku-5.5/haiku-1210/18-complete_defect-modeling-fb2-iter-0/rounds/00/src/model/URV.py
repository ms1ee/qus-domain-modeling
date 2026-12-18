"""URV decomposition."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV factorization A = U @ R @ V.T.

    U is an m x m orthogonal matrix, V is an n x n orthogonal matrix and R is
    an m x n upper triangular matrix (its nonzero block is the leading n x n
    upper triangular part). Requires rows >= cols.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("input must be a 2-dimensional matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("URV decomposition requires rows >= cols")

    # Step 1: A = Q1 @ R1 (R1 is m x n upper triangular).
    Q1, R1 = householder_reflection(A)
    R1n = R1[:n, :]

    # Step 2: RQ-style factorization of R1n = T @ Y^T with T upper triangular,
    # obtained from a QR factorization of the row/column-flipped transpose.
    B = R1n.T[::-1, ::-1]
    Qp, Rp = householder_reflection(B)
    T = Rp.T[::-1, ::-1]
    Yt = Qp.T[::-1, ::-1]

    U = Q1
    R = np.zeros((m, n), dtype=float)
    R[:n, :] = np.triu(T)
    V = Yt.T.copy()
    return U, R, V
