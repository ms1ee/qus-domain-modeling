"""URV decomposition: A = U @ R @ V.T."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Return (U, R, V) with A = U @ R @ V.T.

    U is m x m orthogonal, V is n x n orthogonal and R is m x n
    (lower-trapezoidal, i.e. the nonzero part is on and below the diagonal).

    Construction:
      1. A = Q1 @ R1 via Householder QR (U = Q1).
      2. R1^T = Q2 @ R2 via Householder QR (V = Q2), so R1 = R2^T @ Q2^T.
      3. R = R2^T.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV_factorization expects a 2-D matrix")

    U, R1 = householder_reflection(A)
    Q2, R2 = householder_reflection(R1.T)
    V = Q2
    R = R2.T
    m, n = A.shape
    R = R[:m, :n].copy()
    return U, R, V
