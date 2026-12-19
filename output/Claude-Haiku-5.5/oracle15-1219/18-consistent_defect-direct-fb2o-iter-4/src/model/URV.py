"""URV decomposition: A = U @ R @ V.T with U, V orthogonal and R lower trapezoidal."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV decomposition of A (m x n).

    Steps:
      1. Householder QR of A:           A  = Q1 @ R1   (R1 upper trapezoidal)
      2. Householder QR of R1^T:        R1^T = Q2 @ R2
      3. Hence A = (Q1) @ (R2^T) @ (Q2^T)

    Returns (U, R, V) with U = Q1 (m x m), R = R2^T (m x n, lower trapezoidal),
    V = Q2 (n x n), and A = U @ R @ V.T.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix")

    U, R1 = householder_reflection(A)
    V, R2 = householder_reflection(R1.T)
    R = R2.T

    # Clean up numerical noise above the anti-diagonal structure
    R = np.array(R, dtype=float)
    return U, R, V
