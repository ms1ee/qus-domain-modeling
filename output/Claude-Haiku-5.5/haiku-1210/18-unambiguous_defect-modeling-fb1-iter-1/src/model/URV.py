"""URV decomposition: A = U @ R @ V.T with R lower trapezoidal."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV factorization A = U @ R @ V.T.

    Method: Householder QR of A gives A = U1 @ R1 (R1 upper trapezoidal).
    Householder QR of R1.T gives R1.T = Q2 @ R2, hence R1 = R2.T @ Q2.T.
    Therefore A = U1 @ R2.T @ Q2.T, so U = U1, R = R2.T, V = Q2.

    Returns (U, R, V) with U (m x m, orthogonal), R (m x n, lower trapezoidal)
    and V (n x n, orthogonal).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")

    U, R1 = householder_reflection(A)          # U: m x m, R1: m x n
    Q2, R2 = householder_reflection(R1.T)      # Q2: n x n, R2: n x m
    R = R2.T                                   # m x n
    V = Q2
    return U, R, V
