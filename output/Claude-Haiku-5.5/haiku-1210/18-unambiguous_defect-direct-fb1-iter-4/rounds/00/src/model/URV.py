"""URV decomposition: A = U @ R @ V.T."""
import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute A = U @ R @ V.T.

    Method: QR-factorize A (A = Q1 R1), then QR-factorize R1.T (R1.T = Q2 R2),
    giving A = Q1 @ R2.T @ Q2.T. Hence U = Q1, R = R2.T (lower-triangular
    structure), V = Q2.

    Returns:
        U: m x m orthogonal matrix
        R: m x n matrix (lower-triangular structure)
        V: n x n orthogonal matrix
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix")
    U, R1 = householder_reflection(A)          # U: m x m, R1: m x n
    V, R2 = householder_reflection(R1.T)       # V: n x n, R2: n x m
    R = R2.T.copy()                            # R: m x n
    return U, R, V
