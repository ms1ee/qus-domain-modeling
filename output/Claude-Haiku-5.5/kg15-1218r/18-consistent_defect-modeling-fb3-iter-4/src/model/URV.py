"""URV decomposition built from two Householder QR decompositions."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute the URV decomposition A = U @ R @ V.T.

    U (m x m) and V (n x n) are orthogonal, and R (m x n) is a
    rank-revealing-style middle factor (lower trapezoidal in structure).
    Computed by QR-decomposing A and then QR-decomposing R1.T.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")

    U1, R1 = householder_reflection(A)          # A = U1 @ R1
    Q2, R2 = householder_reflection(R1.T)       # R1.T = Q2 @ R2
    U = U1
    R = R2.T                                    # R1 = R2.T @ Q2.T
    V = Q2                                      # A = U @ R @ V.T
    return U, R, V
