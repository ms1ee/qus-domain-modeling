"""URV decomposition: A = U @ R @ V.T with U and V orthogonal.

Computed by two successive Householder reductions: a QR factorization of A
gives U and an upper-triangular R1; a QR factorization of R1.T then gives V
and makes the middle factor R = R2.T triangular (lower-triangular in form).
"""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Return (U, R, V) such that A = U @ R @ V.T."""
    A = np.array(A, dtype=float, copy=True)
    U, R1 = householder_reflection(A)
    Q2, R2 = householder_reflection(R1.T)
    R = np.array(R2.T, dtype=float)
    V = Q2
    return U, R, V
