"""URV decomposition: A = U @ R @ V.T with U and V orthogonal."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV factorization A = U @ R @ V.T.

    U and V are orthogonal and R is trapezoidal: upper trapezoidal when
    rows >= columns (then V is the identity), lower trapezoidal otherwise.
    The factorization is built from two Householder QR steps.
    Returns (U, R, V).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix")

    m, n = A.shape

    # Step 1: A = U1 @ R1 (R1 upper trapezoidal).
    U, R1 = householder_reflection(A)

    if m >= n:
        return U, R1, np.eye(n, dtype=float)

    # Step 2 (wide matrices): R1^T = Q2 @ R2  =>  R1 = R2^T @ Q2^T.
    Q2, R2 = householder_reflection(R1.T)
    R = R2.T
    V = Q2
    return U, R, V
