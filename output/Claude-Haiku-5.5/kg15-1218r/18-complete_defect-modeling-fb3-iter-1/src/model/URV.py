"""URV decomposition: A = U @ R @ V.T with R upper triangular."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV factorization A = U @ R @ V.T.

    Step 1: A.T = Q2 @ R2 (Householder), so A = L @ Q2.T with L = R2.T (lower trapezoidal).
    Step 2: L = Q3 @ R3 (Householder), so A = Q3 @ R3 @ Q2.T.

    Returns (U, R, V) with U (m x m) and V (n x n) orthogonal, R (m x n) upper triangular.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a two-dimensional matrix.")
    n = A.shape[1]

    Q2, R2 = householder_reflection(A.T)      # Q2: n x n, R2: n x m
    L = R2.T                                   # m x n, lower trapezoidal
    U, R = householder_reflection(L)           # U: m x m, R: m x n, upper triangular
    V = Q2[:, :n] if Q2.shape[1] >= n else Q2
    return U, R, V
