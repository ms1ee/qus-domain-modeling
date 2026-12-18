"""URV decomposition: A = U @ R @ V.T with R lower triangular."""
import numpy as np

from .HouseHold import householder_reflection


def URV_factorization(A):
    """Compute A = U @ R @ V.T.

    Method: Householder QR of A (A = Q1 @ R1), then Householder QR of R1.T
    (R1.T = Q2 @ R2). Hence A = Q1 @ R2.T @ Q2.T, so U = Q1, R = R2.T, V = Q2.
    U is (m, m), R is (m, n) lower triangular, V is (n, n) and orthogonal.
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix")

    Q1, R1 = householder_reflection(A)
    Q2, R2 = householder_reflection(R1.T)

    U = Q1
    R = R2.T
    V = Q2
    return U, R, V
