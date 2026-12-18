"""URV decomposition: A = U @ R @ V.T with U and V orthogonal.

The factorization is computed with a sequence of Householder reductions:
    A   = Q1 R1                (QR of A)
    R1^T = Q2 R2               (QR of R1^T, giving R1 = R2^T Q2^T)
    L   = R2^T                 (lower trapezoidal)
    L   = Q3 R3                (QR of L)
so A = (Q1 Q3) R3 Q2^T, where R3 is upper triangular.
"""
import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Return (U, R, V) such that A = U @ R @ V.T.

    U (m x m) and V (n x n) are orthogonal; R (m x n) is upper triangular.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")

    Q1, R1 = householder_reflection(A)
    Q2, R2 = householder_reflection(R1.T)
    L = R2.T
    Q3, R3 = householder_reflection(L)

    U = Q1 @ Q3
    R = R3
    V = Q2
    return U, R, V
