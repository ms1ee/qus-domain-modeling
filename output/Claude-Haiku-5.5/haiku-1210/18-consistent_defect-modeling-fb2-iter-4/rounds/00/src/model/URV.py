"""URV decomposition: A = U @ R @ V.T with U and V orthogonal and R triangular."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV decomposition A = U @ R @ V.T.

    Method:
      1. Householder QR of A:        A = Q1 @ R1          (R1 upper trapezoidal)
      2. Householder QR of R1.T:     R1.T = Q2 @ R2       (R2 upper trapezoidal)
      3. Hence A = Q1 @ R2.T @ Q2.T, so U = Q1, R = R2.T (lower trapezoidal), V = Q2.

    Returns (U, R, V) with U (m x m) orthogonal, R (m x n) triangular, V (n x n) orthogonal.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")

    U, R1 = householder_reflection(A)
    V, R2 = householder_reflection(R1.T)
    R = R2.T
    R = np.where(np.abs(R) < 1e-14, 0.0, R)
    return U, R, V
