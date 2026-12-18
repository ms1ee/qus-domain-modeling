"""URV decomposition."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV decomposition A = U @ R @ V.T.

    Method: Householder QR of A gives A = Q1 @ R1; then Householder QR of
    R1.T gives R1.T = Q2 @ R2, so R1 = R2.T @ Q2.T. Hence U = Q1,
    R = R2.T (lower trapezoidal), V = Q2. U and V are orthogonal.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("matrix must be two-dimensional")

    U, R1 = householder_reflection(A)
    Q2, R2 = householder_reflection(R1.T)
    R = R2.T
    V = Q2
    return U, R, V
