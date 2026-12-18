"""URV decomposition: A = U @ R @ V.T with U, V orthogonal and R triangular."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV factorization of A.

    Procedure:
      1. Householder QR of A:           A   = Q1 @ R1          (R1 upper triangular)
      2. Householder QR of R1 transpose: R1.T = Q2 @ R2
         => R1 = R2.T @ Q2.T
      3. Hence A = Q1 @ R2.T @ Q2.T.

    Returns (U, R, V) with A = U @ R @ V.T, where
      U = Q1 (m x m, orthogonal),
      R = R2.T (m x n, triangular),
      V = Q2 (n x n, orthogonal).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Input must be a 2-D matrix.")

    U, R1 = householder_reflection(A)
    V, R2 = householder_reflection(R1.T)
    R = R2.T.copy()
    return U, R, V
