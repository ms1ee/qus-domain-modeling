"""URV decomposition: A = U @ R @ V.T."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV decomposition A = U @ R @ V.T.

    Method: Householder QR of A gives A = Q1 @ R1. Householder QR of R1.T gives
    R1.T = Q2 @ R2, hence R1 = R2.T @ Q2.T and A = Q1 @ R2.T @ Q2.T.

    Returns
    -------
    U : ndarray, shape (m, m) orthogonal
    R : ndarray, shape (m, n)
    V : ndarray, shape (n, n) orthogonal
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")

    U, R1 = householder_reflection(A)
    V, R2 = householder_reflection(R1.T)
    R = R2.T.copy()
    return U, R, V
