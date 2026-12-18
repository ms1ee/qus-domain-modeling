"""URV decomposition: A = U @ R @ V.T with U, V orthogonal and R lower
triangular (for m >= n it is the block-lower-triangular form)."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV factorization of A.

    Returns (U, R, V) with U of shape (m, m) orthogonal, R of shape (m, n)
    lower triangular, V of shape (n, n) orthogonal, and A = U @ R @ V.T.

    Method: A = Q1 R1 (Householder), then R1.T = Q2 R2 (Householder), so
    A = Q1 R2.T Q2.T. Hence U = Q1, R = R2.T, V = Q2.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")

    U, R1 = householder_reflection(A)
    V, R2 = householder_reflection(R1.T)
    R = np.array(R2.T, dtype=float)
    return U, R, V
