"""URV decomposition: A = U @ R @ V.T with U, V orthogonal and R lower-triangular-like."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV decomposition A = U @ R @ V.T.

    U (m x m) and V (n x n) are orthogonal; R (m x n) is lower triangular
    (its nonzero entries are concentrated in the leading rows/columns, so
    the rank of A is revealed by the leading block of R).

    Method: Householder QR of A gives A = Q1 @ R1 (R1 upper triangular).
    Then Householder QR of R1.T gives R1.T = Q2 @ R2, so R1 = R2.T @ Q2.T.
    Hence A = Q1 @ R2.T @ Q2.T, i.e. U = Q1, R = R2.T, V = Q2.
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix")

    U, R1 = householder_reflection(A)
    V, R2 = householder_reflection(R1.T)
    R = R2.T
    return U, R, V
