"""URV decomposition: A = U @ R @ V.T with R lower-trapezoidal."""

import numpy as np

from .HouseHold import householder_reflection


def _as_matrix(A):
    arr = np.asarray(A, dtype=float)
    if arr.ndim != 2 or arr.size == 0:
        raise ValueError("A must be a non-empty 2-D matrix")
    return arr


def URV_factorization(A):
    """Return (U, R, V) with A = U @ R @ V.T.

    Computed by a Householder QR of A (A = Q1 @ R1) followed by a Householder
    QR of R1.T (R1.T = Q2 @ R2), giving U = Q1, V = Q2 and R = R2.T.
    U and V are orthogonal; R is lower-trapezoidal.
    """
    A = _as_matrix(A)
    Q1, R1 = householder_reflection(A)
    Q2, R2 = householder_reflection(R1.T)
    U = Q1
    R = R2.T
    V = Q2
    return U, R, V
