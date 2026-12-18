"""URV decomposition: A = U @ R @ V.T."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute the URV decomposition of A.

    Method: QR-decompose A = U1 R1, then QR-decompose R1^T = V R2^T,
    giving A = U1 @ R2^T @ V^T. Returns (U, R, V) where U is (m, m)
    orthogonal, R is (m, n) (lower-trapezoidal), V is (n, n) orthogonal,
    and A = U @ R @ V.T.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix.")

    U, R1 = householder_reflection(A)
    V, R2t = householder_reflection(R1.T)
    R = R2t.T
    return U, R, V
