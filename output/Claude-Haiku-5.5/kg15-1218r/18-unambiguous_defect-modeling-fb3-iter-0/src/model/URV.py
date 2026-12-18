"""URV decomposition built from two Householder QR factorizations."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute A = U R V^T.

    U is m x m orthogonal, R is m x n lower trapezoidal (triangular when
    m == n), V is n x n orthogonal.

    Method: A = U1 R1 (Householder QR); then R1^T = V R2' (Householder QR),
    so R1 = R2'^T V^T and R = R2'^T.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix")
    U, R1 = householder_reflection(A)
    V, R2 = householder_reflection(R1.T)
    R = R2.T
    return U, R, V
