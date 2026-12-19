"""URV decomposition: A = U @ R @ V.T."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV decomposition A = U @ R @ V.T.

    Two orthogonal reductions are applied:
      1. A = U1 @ R1 (Householder QR), with U1 orthogonal (m x m).
      2. R1.T = Q2 @ R2 (Householder QR), with Q2 orthogonal (n x n).
    Hence A = U1 @ R2.T @ Q2.T, giving U = U1, R = R2.T (lower
    trapezoidal, m x n) and V = Q2 (n x n).

    Returns (U, R, V) with A = U @ R @ V.T.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")

    U1, R1 = householder_reflection(A)
    Q2, R2 = householder_reflection(R1.T)

    U = U1
    R = R2.T
    V = Q2
    return U, R, V
