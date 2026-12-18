"""URV decomposition: A = U @ R @ V.T."""

from .HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV-type factorization A = U @ R @ V.T.

    Two orthogonal reductions are applied:
      1. A = Q1 @ R1               (R1 upper trapezoidal)
      2. R1.T = Q2 @ R2            (R2 upper trapezoidal)
    so that A = Q1 @ R2.T @ Q2.T. Hence U = Q1, V = Q2 and R = R2.T.
    R is m x n and triangular (lower trapezoidal in this ordering).
    Returns (U, R, V) with U m x m orthogonal and V n x n orthogonal.
    """
    U, R1 = householder_reflection(A)
    V, R2 = householder_reflection(R1.T)
    R = R2.T
    return U, R, V
