"""URV decomposition.

Computes A = U @ R @ V.T where U and V are orthogonal and R is lower
trapezoidal. It is obtained by a QR decomposition of A followed by a QR
decomposition of the transpose of the resulting upper triangular factor.
"""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Return (U, R, V) such that A = U @ R @ V.T.

    Args:
        A: array-like matrix of shape (m, n).

    Returns:
        U: orthogonal numpy array of shape (m, m).
        R: lower trapezoidal numpy array of shape (m, n).
        V: orthogonal numpy array of shape (n, n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a two-dimensional matrix.")

    # Step 1: A = U1 @ R1 (R1 upper trapezoidal, m x n).
    U, R1 = householder_reflection(A)

    # Step 2: R1^T = Q2 @ R2 (n x m), so R1 = R2^T @ Q2^T.
    Q2, R2 = householder_reflection(R1.T)

    V = Q2
    R = R2.T  # lower trapezoidal, m x n
    return U, R, V
