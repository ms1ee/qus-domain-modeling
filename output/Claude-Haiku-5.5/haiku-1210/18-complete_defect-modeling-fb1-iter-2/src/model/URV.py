"""URV decomposition."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute the URV factorization A = U @ R @ V.T.

    U is m x m orthogonal, R is m x n upper trapezoidal, V is n x n orthogonal.
    Derivation: QR of A.T gives A.T = Q1 @ R1, so A = R1.T @ Q1.T. QR of
    R1.T gives R1.T = Q2 @ R2, hence A = Q2 @ R2 @ Q1.T with U = Q2,
    R = R2 and V = Q1.

    Returns:
        (U, R, V)
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    if not np.all(np.isfinite(A)):
        raise ValueError("matrix contains non-finite values")

    Q1, R1 = householder_reflection(A.T)      # A.T = Q1 @ R1, Q1: n x n
    Q2, R2 = householder_reflection(R1.T)     # R1.T = Q2 @ R2, Q2: m x m
    U = Q2
    R = R2
    V = Q1
    return U, R, V
