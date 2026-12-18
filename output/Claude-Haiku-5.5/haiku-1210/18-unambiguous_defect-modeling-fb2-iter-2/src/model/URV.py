"""URV decomposition: A = U @ R @ V.T."""

import numpy as np

from model.HouseHold import householder_qr


def URV_factorization(A):
    """Return (U, R, V) with A = U @ R @ V.T.

    U (m x m) and V (n x n) are orthogonal; R (m x n) is lower triangular,
    with trailing zero rows/columns revealing the rank when A is rank deficient.
    Construction: column-pivoted QR of A, followed by QR of R1.T.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a two-dimensional matrix")
    m, n = A.shape

    # A[:, perm] = U1 @ R1   ->   A = U1 @ R1 @ Pi.T, with Pi = I[:, perm]
    U1, R1, perm = householder_qr(A, pivot=True)

    # R1.T = Q2 @ R2   ->   R1 = R2.T @ Q2.T
    Q2, R2, _ = householder_qr(R1.T, pivot=False)

    U = U1
    R = np.array(R2.T, dtype=float)
    Pi = np.eye(n)[:, perm]
    V = Pi @ Q2
    return U, R, V
