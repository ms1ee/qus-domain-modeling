"""URV decomposition: A = U @ R @ V.T."""
import numpy as np

from .HouseHold import householder_reflection


def URV_factorization(A):
    """Return (U, R, V) with A = U @ R @ V.T.

    U (m x m) and V (n x n) are orthogonal; R (m x n) is lower trapezoidal.
    Computed by a Householder QR of A followed by a Householder QR of the
    transpose of the resulting upper-trapezoidal factor.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")

    U, R1 = householder_reflection(A)          # A = U @ R1
    Q2, R2 = householder_reflection(R1.T)      # R1.T = Q2 @ R2
    R = R2.T                                   # R1 = R @ Q2.T
    V = Q2
    return U, R, V
