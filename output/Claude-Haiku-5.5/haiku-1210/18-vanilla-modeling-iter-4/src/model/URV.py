"""URV decomposition: A = U @ R @ V.T with R upper trapezoidal."""

import numpy as np

from model.HouseHold import _householder_qr


def URV_factorization(A):
    """Compute the URV factorization A = U @ R @ V.T.

    U (m x m) and V (n x n) are orthogonal and R (m x n) is upper trapezoidal.
    Built from a Householder QR of A followed by an RQ-type reduction of the
    resulting triangular factor, implemented via row/column reversal.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Input must be a 2-D matrix.")

    # Step 1: A = Q1 @ R1
    Q1, R1 = _householder_qr(A)

    # Step 2: B = R1 @ Jn (reverse columns); B.T = Q2 @ R2
    B = R1[:, ::-1]
    Q2, R2 = _householder_qr(B.T)

    # T = R2.T is lower trapezoidal and R1 = T @ Q2.T @ Jn
    T = R2.T
    # Reversing rows and columns turns the lower trapezoidal T into upper trapezoidal Rf
    R = T[::-1, ::-1]
    # Vt = Jn @ Q2.T @ Jn
    Vt = Q2.T[::-1, ::-1]
    # U = Q1 @ Jm
    U = Q1[:, ::-1]

    V = Vt.T
    return U, R, V
