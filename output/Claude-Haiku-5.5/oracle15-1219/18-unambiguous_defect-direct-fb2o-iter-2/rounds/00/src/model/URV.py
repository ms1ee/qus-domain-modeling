"""URV decomposition: A = U @ R @ V.T.

U and V are orthogonal, and R is lower-trapezoidal (its nonzero entries lie
on or below the main diagonal). The factorization is obtained by a Householder
QR of A followed by a Householder QR of R^T, which acts as a right-side
orthogonal reduction of the upper-trapezoidal factor.
"""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Return (U, R, V) with A = U @ R @ V.T.

    U is m x m orthogonal, R is m x n lower-trapezoidal, V is n x n orthogonal.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix.")

    # Left reduction: A = Q1 @ R1, R1 upper trapezoidal (m x n)
    U, R1 = householder_reflection(A)

    # Right reduction: R1^T = Q2 @ R2  ->  R1 = R2^T @ Q2^T
    Q2, R2 = householder_reflection(R1.T)
    R = R2.T
    V = Q2

    # Clean up round-off above the diagonal
    m, n = R.shape
    for i in range(m):
        for j in range(i + 1, n):
            R[i, j] = 0.0
    return U, R, V
