"""URV decomposition: A = U @ R @ V.T."""

import numpy as np

from .HouseHold import householder_reflection


def URV_factorization(A):
    """Compute the URV decomposition of A.

    Returns (U, R, V) with A = U @ R @ V.T, where U (m x m) and V (n x n)
    are orthogonal and R (m x n) is a lower-triangular-like (anti-triangular
    after transposition) matrix produced by two successive QR reductions.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix.")

    # Step 1: A = U1 @ R1 (Householder QR).
    U, R1 = householder_reflection(A)
    # Step 2: R1^T = V1 @ R2 (QR of the transpose), so R1 = R2^T @ V1^T.
    V, R2 = householder_reflection(R1.T)
    R = R2.T
    # A = U @ R1 = U @ R2^T @ V1^T = U @ R @ V.T
    return U, R, V
