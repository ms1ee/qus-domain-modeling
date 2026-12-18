"""URV decomposition: A = U @ R @ V.T."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV factorization A = U @ R @ V.T.

    U is m x m orthogonal, V is n x n orthogonal and R is m x n. The
    factorization is obtained by a QR decomposition of A followed by a QR
    decomposition of the transpose of the triangular factor. R is lower
    triangular in the sense that all entries above its anti-diagonal
    structure are zero (R[i, j] == 0 for j > i after the second reduction).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")
    m, n = A.shape

    # Step 1: A = Q1 @ R1
    U, R1 = householder_reflection(A)          # U: m x m, R1: m x n
    # Step 2: R1.T = Q2 @ R2  ->  R1 = R2.T @ Q2.T
    Q2, R2 = householder_reflection(R1.T)      # Q2: n x n, R2: n x m
    R = R2.T                                    # m x n
    V = Q2                                      # n x n

    return U, R, V
