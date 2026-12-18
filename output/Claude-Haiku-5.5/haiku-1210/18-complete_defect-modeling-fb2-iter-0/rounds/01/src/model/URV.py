"""URV decomposition."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV factorization A = U @ R @ V.T.

    For an m x n input:
      U is m x m orthogonal,
      R is m x n upper triangular (upper trapezoidal when m < n),
      V is n x n orthogonal.
    Works for any shape (rows >= cols, rows < cols, or square).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("input must be a 2-dimensional matrix")
    m, n = A.shape

    # Step 1: A = Q1 @ R1, with Q1 m x m and R1 m x n upper triangular.
    Q1, R1 = householder_reflection(A)

    # Step 2: RQ-style factorization R1 = T @ Yt, with T m x n upper
    # triangular and Yt n x n orthogonal. Obtained from a QR factorization
    # of the row/column-flipped transpose of R1.
    B = R1.T[::-1, ::-1]              # n x m
    Qp, Rp = householder_reflection(B)  # Qp: n x n, Rp: n x m
    T = Rp.T[::-1, ::-1]              # m x n
    Yt = Qp.T[::-1, ::-1]             # n x n

    U = Q1
    R = np.triu(T)
    V = Yt.T.copy()
    return U, R, V
