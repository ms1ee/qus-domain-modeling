"""URV decomposition: A = U @ R @ V.T with U, V orthogonal and R upper triangular."""

import numpy as np

from .HouseHold import householder_reflection


def URV_factorization(A):
    """Compute the URV factorization A = U @ R @ V.T.

    Construction:
      1. QR of A.T:  A.T = Q1 @ R1, so A = L @ Q1.T with L = R1.T (lower-trapezoidal).
      2. QR of L:    L = U @ R, so A = U @ R @ Q1.T.
    Returns U (m x m, orthogonal), R (m x n, upper triangular), V (n x n, orthogonal).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix.")

    Q1, R1 = householder_reflection(A.T)   # A.T = Q1 @ R1
    L = R1.T                                # A = L @ Q1.T
    U, R = householder_reflection(L)        # L = U @ R
    V = Q1                                  # A = U @ R @ V.T
    return U, R, V
