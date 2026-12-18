"""URV decomposition: A = U @ R @ V.T."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV factorization of A.

    Returns (U, R, V) with A = U @ R @ V.T, where U (m x m) and V (n x n)
    are orthogonal and R (m x n) is lower triangular.

    Construction: a Householder QR of A gives A = Q1 @ R1; a Householder
    QR of R1.T gives R1.T = Q2 @ R2, hence R1 = R2.T @ Q2.T and
    A = Q1 @ R2.T @ Q2.T. Therefore U = Q1, R = R2.T, V = Q2.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("matrix must be two-dimensional")

    U, R1 = householder_reflection(A)
    V, R2 = householder_reflection(R1.T)
    R = R2.T.copy()
    # Clean up numerical noise outside the lower triangular pattern.
    R = np.tril(R)
    return U, R, V
