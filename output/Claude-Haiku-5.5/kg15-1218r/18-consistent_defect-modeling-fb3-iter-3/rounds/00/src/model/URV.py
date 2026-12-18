"""URV decomposition: A = U @ R @ V.T."""

import numpy as np

from .HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV factorization A = U @ R @ V.T.

    U (m x m) and V (n x n) are orthogonal and R (m x n) is lower
    trapezoidal, so rank deficiency appears as zero rows at the bottom
    and zero columns at the right of the leading block.

    Construction:
      1. A = Q1 @ R1                 (Householder QR of A)
      2. R1.T = Q2 @ R2              (Householder QR of R1.T)
      3. A = Q1 @ R2.T @ Q2.T
    so U = Q1, R = R2.T, V = Q2.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix.")

    U, R1 = householder_reflection(A)
    R1 = R1[: A.shape[0], : A.shape[1]]
    V, R2 = householder_reflection(R1.T)
    R = R2.T[: A.shape[0], : A.shape[1]].copy()
    return U, R, V
