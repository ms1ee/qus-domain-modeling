"""URV decomposition: A = U @ R @ V.T."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV factorization A = U @ R @ V.T.

    U (m x m) and V (n x n) are orthogonal. The construction is:
      1. A = Q1 @ R1                     (Householder QR of A)
      2. M = R1; the flipped transpose of M is QR-factorized: X = J M^T J = Q2 R2
      3. Hence M = (J R2^T J) (J Q2^T J), so R = J R2^T J and V = J Q2 J.
    Returns (U, R, V).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix.")

    U, R1 = householder_reflection(A)          # A = U @ R1
    M = R1                                     # m x n
    X = M.T[::-1, ::-1]                        # J M^T J, n x m
    Q2, R2 = householder_reflection(X)         # X = Q2 @ R2
    R = R2.T[::-1, ::-1]                       # m x n
    V = Q2[::-1, ::-1]                         # n x n, orthogonal

    return U, R, V
