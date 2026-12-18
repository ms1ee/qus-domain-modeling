"""URV decomposition: A = U @ R @ V.T with U, V orthogonal and R lower triangular."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV factorization of A (m x n).

    Returns (U, R, V) with U (m x m) and V (n x n) orthogonal, and R (m x n)
    lower trapezoidal, such that A = U @ R @ V.T.

    Construction: a Householder QR of A gives A = Q1 @ R1; a Householder QR
    of R1.T gives R1.T = Q2 @ R2, hence R1 = R2.T @ Q2.T. Therefore
    A = Q1 @ R2.T @ Q2.T, i.e. U = Q1, R = R2.T, V = Q2.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix")

    Q1, R1 = householder_reflection(A)
    Q2, R2 = householder_reflection(R1.T)

    U = Q1
    R = R2.T
    V = Q2
    return U, R, V
