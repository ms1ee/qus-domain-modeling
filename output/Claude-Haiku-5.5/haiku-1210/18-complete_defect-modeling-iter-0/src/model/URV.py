"""URV decomposition: A = U @ R @ V.T with U and V orthogonal and R lower trapezoidal."""
import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute A = U @ R @ V.T.

    Method: Householder QR of A gives A = Q1 R1; then Householder QR of R1^T
    gives R1^T = Q2 R2, so A = (Q1 R2^T) Q2^T. Hence U = Q1, R = R2^T and
    V = Q2. U (m x m) and V (n x n) are orthogonal; R (m x n) is lower trapezoidal.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix.")

    Q1, R1 = householder_reflection(A)          # A = Q1 @ R1
    Q2, R2 = householder_reflection(R1.T)       # R1^T = Q2 @ R2
    U = Q1
    R = R2.T
    V = Q2
    return U, R, V
