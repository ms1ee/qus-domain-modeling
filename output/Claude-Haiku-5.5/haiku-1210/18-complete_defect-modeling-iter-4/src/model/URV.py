"""URV decomposition: A = U @ R @ V.T with R lower trapezoidal."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute the URV factorization A = U @ R @ V.T.

    Method: Householder QR of A gives A = Q1 R1 (R1 upper trapezoidal).
    A second Householder QR of R1^T gives R1^T = Q2 R2, hence
    R1 = R2^T Q2^T and A = Q1 R2^T Q2^T.

    Returns:
        (U, R, V): U is m x m orthogonal, R is m x n lower trapezoidal,
        V is n x n orthogonal, and A = U @ R @ V.T.
    """
    A = np.asarray(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("Input must be a 2-D matrix.")

    U, R1 = householder_reflection(A)
    Q2, R2 = householder_reflection(R1.T)
    R = R2.T
    V = Q2
    return U, R, V
