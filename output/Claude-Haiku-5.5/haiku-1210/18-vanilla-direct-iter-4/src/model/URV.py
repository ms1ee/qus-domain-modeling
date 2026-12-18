"""URV decomposition."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """
    Compute a URV decomposition A = U @ R @ V.T.

    U is m x m orthogonal, V is n x n orthogonal, and R is m x n
    (lower trapezoidal, so that its nonzero block is concentrated in the
    leading rows/columns as produced by the two-stage Householder reduction).

    Procedure:
      1. A = Q1 @ R1          (Householder QR of A)
      2. R1.T = Q2 @ R2       (Householder QR of R1 transposed)
      3. Hence A = Q1 @ R2.T @ Q2.T, so U = Q1, R = R2.T, V = Q2.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix.")

    Q1, R1 = householder_reflection(A)
    Q2, R2 = householder_reflection(R1.T)
    R = R2.T
    U = Q1
    V = Q2
    return U, R, V
