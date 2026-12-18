"""URV decomposition: A = U @ R @ V.T."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV factorization A = U @ R @ V.T.

    Obtained by two orthogonal reductions:
      A   = Q1 R1           (Householder QR, U = Q1 orthogonal m x m)
      R1^T = Q2 R2          (Householder QR, V = Q2 orthogonal n x n)
    so that A = Q1 (R2^T) Q2^T.  R = R2^T is m x n lower-trapezoidal.

    Returns (U, R, V) with A = U @ R @ V.T.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix.")

    U, R1 = householder_reflection(A)          # U: m x m, R1: m x n
    V, R2 = householder_reflection(R1.T)       # V: n x n, R2: n x m
    R = R2.T.copy()                            # R: m x n
    return U, R, V
