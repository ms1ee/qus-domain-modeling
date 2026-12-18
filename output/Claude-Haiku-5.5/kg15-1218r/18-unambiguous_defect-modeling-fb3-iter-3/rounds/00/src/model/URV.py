"""URV decomposition: A = U @ R @ V.T."""

import numpy as np

from .HouseHold import householder_reflection


def URV_factorization(A):
    """Compute the URV decomposition A = U @ R @ V.T.

    Method: a Householder QR of A gives A = Q1 @ R1; a second Householder QR of
    R1.T gives R1.T = Q2 @ R2, hence A = Q1 @ R2.T @ Q2.T.
    Setting U = Q1, R = R2.T (lower trapezoidal) and V = Q2 yields the URV form.

    Returns:
        (U, R, V) with U (m x m) and V (n x n) orthogonal, R of shape m x n.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix.")

    U, R1 = householder_reflection(A)
    V, R2 = householder_reflection(R1.T)
    R = R2.T
    return U, R, V
