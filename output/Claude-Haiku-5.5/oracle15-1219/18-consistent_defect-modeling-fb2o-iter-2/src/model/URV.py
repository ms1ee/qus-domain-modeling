"""URV decomposition: A = U @ R @ V.T."""
import numpy as np

from .HouseHold import householder_reflection


def URV_factorization(A):
    """Compute A = U @ R @ V.T.

    Obtained from a Householder QR of A (A = Q1 R1) followed by a Householder
    QR of R1.T (R1.T = Q2 R2), giving U = Q1, R = R2.T and V = Q2.
    U is m x m orthogonal, R is m x n (lower trapezoidal), V is n x n orthogonal.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix.")

    U, R1 = householder_reflection(A)
    Q2, R2 = householder_reflection(R1.T)
    R = R2.T
    V = Q2
    return U, R, V
