"""URV decomposition: A = U @ R @ V.T with orthogonal U and V and R lower triangular."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV factorization.

    Returns (U, R, V) with A = U @ R @ V.T, where U (m, m) and V (n, n) are
    orthogonal and R (m, n) is lower triangular (zero above the diagonal).

    Construction: A = Q1 R1 (Householder), then R1.T = Q2 R2 (Householder),
    which gives A = Q1 (R2.T) Q2.T.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Matrix must be two-dimensional")

    Q1, R1 = householder_reflection(A)
    Q2, R2 = householder_reflection(R1.T)

    U = Q1
    R = np.tril(R2.T)
    V = Q2
    return U, R, V
