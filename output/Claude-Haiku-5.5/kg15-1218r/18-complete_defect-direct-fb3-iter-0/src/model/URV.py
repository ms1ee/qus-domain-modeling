"""URV decomposition: A = U @ R @ V.T."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV factorization A = U @ R @ V.T.

    U (m x m) and V (n x n) are orthogonal; R (m x n) is lower trapezoidal.
    Obtained by a QR factorization of A followed by a QR factorization of the
    transpose of its triangular factor.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("matrix must be two-dimensional")

    # A = U1 @ R1 with R1 upper trapezoidal (m x n)
    U1, R1 = householder_reflection(A)
    # R1.T = Q2 @ R2 with Q2 (n x n), R2 (n x m) upper trapezoidal
    Q2, R2 = householder_reflection(R1.T)
    R2 = np.triu(R2)

    # R1 = R2.T @ Q2.T, hence A = U1 @ R2.T @ Q2.T
    U = U1
    R = R2.T.copy()
    V = Q2
    return U, R, V
