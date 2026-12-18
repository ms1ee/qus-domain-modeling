"""URV decomposition: A = U @ R @ V.T."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Return (U, R, V) with A = U @ R @ V.T.

    U (m x m) and V (n x n) are orthogonal; R (m x n) is lower triangular.
    Computed as A = Q1 R1 (Householder), then R1.T = Q2 R2 (Householder),
    giving U = Q1, R = R2.T, V = Q2.
    """
    M = np.array(A, dtype=float, copy=True)
    if M.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    U, R1 = householder_reflection(M)
    V, R2 = householder_reflection(R1.T)
    R = R2.T
    return U, R, V
