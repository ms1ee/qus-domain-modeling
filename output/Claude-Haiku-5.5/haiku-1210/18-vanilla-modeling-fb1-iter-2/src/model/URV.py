"""URV decomposition: A = U @ R @ V.T with R lower triangular (m x n)."""

import numpy as np

from model.HouseHold import _householder_qr


def URV_factorization(A):
    """Compute the URV factorization A = U @ R @ V.T.

    U is m x m orthogonal, V is n x n orthogonal and R is m x n
    (lower triangular in the leading block). Computed by two successive
    Householder QR factorizations: A = Q R0 and R0.T = Q2 R1.
    Returns (U, R, V).
    """
    A = np.asarray(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix.")

    Q, R0 = _householder_qr(A)          # A = Q @ R0
    Q2, R1 = _householder_qr(R0.T)      # R0.T = Q2 @ R1  => R0 = R1.T @ Q2.T

    U = Q
    R = R1.T
    V = Q2
    return U, R, V
