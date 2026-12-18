"""URV decomposition: A = U @ R @ V.T with R lower triangular."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV factorization of A (m x n).

    Returns (U, R, V) with U (m x m) and V (n x n) orthogonal, R (m x n)
    lower triangular, and A = U @ R @ V.T.

    The factorization is obtained by a Householder QR of A (A = Q1 R1)
    followed by a Householder QR of R1 transposed (R1.T = Q2 R2), giving
    A = Q1 (R2.T) Q2.T.
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix")
    m, n = A.shape
    if m == 0 or n == 0:
        raise ValueError("matrix is empty")

    U, R1 = householder_reflection(A)          # U: m x m, R1: m x n
    V, R2_T_full = householder_reflection(R1.T)  # V: n x n, R2: n x m
    R = R2_T_full.T                            # R: m x n, lower triangular

    # Clean numerical noise above the diagonal
    R = np.tril(R)
    return U, R, V
