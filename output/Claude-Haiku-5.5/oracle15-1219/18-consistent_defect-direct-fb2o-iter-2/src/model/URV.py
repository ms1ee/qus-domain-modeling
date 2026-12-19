"""URV decomposition: A = U @ R @ V.T."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV factorization A = U @ R @ V.T.

    A is m x n. Returns:
        U: m x m orthogonal matrix
        R: m x n middle matrix (lower triangular in its leading block)
        V: n x n orthogonal matrix

    The factorization is obtained by a QR decomposition of A (A = Q1 R1)
    followed by a QR decomposition of R1.T (R1.T = Q2 R2), so that
    R1 = R2.T @ Q2.T and hence A = Q1 @ R2.T @ Q2.T.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")

    U, R1 = householder_reflection(A)      # A = U @ R1
    V, R2t = householder_reflection(R1.T)  # R1.T = V @ R2t
    R = R2t.T                              # m x n

    return U, R, V
