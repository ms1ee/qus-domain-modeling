"""URV decomposition: A = U @ R @ V.T with orthogonal U and V."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV decomposition of A.

    Returns (U, R, V) with U (m x m) and V (n x n) orthogonal, R (m x n)
    lower triangular (zero above the main diagonal), and A = U @ R @ V.T.

    Construction: a Householder QR of A gives A = U R1, then a Householder QR
    of R1.T gives R1.T = V R2, so R1 = R2.T V.T and R = R2.T.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("input must be a 2-D matrix")

    U, R1 = householder_reflection(A)
    V, R2 = householder_reflection(R1.T)
    R = R2.T
    R[np.abs(R) < 1e-14] = 0.0
    return U, R, V
