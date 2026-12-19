import numpy as np

from .HouseHold import householder_reflection


def URV_factorization(A):
    """
    URV decomposition.

    Returns (U, R, V) with A = U @ R @ V.T, where U (m x m) and V (n x n)
    are orthogonal and R (m x n) is a lower-triangular-type middle factor.
    Computed as a QR factorization of A followed by a QR factorization of
    the transpose of the resulting triangular factor.
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix")

    # Step 1: A = U1 @ R1
    U, R1 = householder_reflection(A)

    # Step 2: R1^T = Q2 @ R2  =>  R1 = R2^T @ Q2^T
    Q2, R2 = householder_reflection(R1.T)

    V = Q2
    R = R2.T
    return U, R, V
