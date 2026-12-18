"""URV decomposition: A = U @ R @ V.T.

Computed by two Householder QR steps:
    A      = U1 @ R1                 (QR of A)
    R1.T   = V  @ R2                 (QR of R1 transposed)
so that A = U1 @ R2.T @ V.T. Here U = U1 (orthogonal), V orthogonal, and
R = R2.T (a lower-triangular middle factor, which exposes the rank of A
through its trailing zero rows/columns).
"""

import numpy as np

from .HouseHold import householder_qr


def URV_factorization(A):
    """Return (U, R, V) such that A = U @ R @ V.T."""
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix.")

    U, R1 = householder_qr(A)
    V, R2 = householder_qr(R1.T)
    R = R2.T
    return U, R, V
