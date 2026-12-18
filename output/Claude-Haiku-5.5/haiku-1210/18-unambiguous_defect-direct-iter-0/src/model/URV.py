"""URV decomposition built from two orthogonal reductions."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV factorization A = U @ R @ V.T.

    The factorization is obtained by two Householder QR steps:
      1. A = U1 @ R1                (U1 orthogonal, R1 upper triangular)
      2. R1.T = V @ R2              (V orthogonal, R2 upper triangular)
    which gives A = U1 @ R2.T @ V.T. Thus U = U1 (m x m), R = R2.T (m x n,
    lower triangular) and V = V (n x n), all with A = U @ R @ V.T.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix.")

    U, R1 = householder_reflection(A)
    V, R2 = householder_reflection(R1.T)
    R = R2.T
    return U, R, V
