import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """
    URV decomposition.

    Returns (U, R, V) with U m x m orthogonal, V n x n orthogonal,
    R m x n lower-trapezoidal (rank-revealing structure), such that
    A = U @ R @ V.T.

    Method: QR of A gives A = U @ R1; QR of R1.T gives R1.T = V @ R2,
    hence R1 = R2.T @ V.T and R = R2.T.
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("matrix must be two-dimensional")

    U, R1 = householder_reflection(A)
    W = R1.T
    V, R2 = householder_reflection(W)
    R = np.triu(R2).T
    return U, R, V
