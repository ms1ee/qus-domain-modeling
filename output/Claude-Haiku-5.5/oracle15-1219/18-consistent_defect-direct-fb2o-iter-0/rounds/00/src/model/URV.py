"""URV decomposition: A = U @ R @ V.T."""

import numpy as np

from .HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV factorization A = U @ R @ V.T.

    U (m x m) and V (n x n) are orthogonal. R (m x n) is upper-triangular
    in its leading block.

    Method: a Householder QR of A gives A = Q1 @ B. A Householder QR of the
    flipped (row- and column-reversed) B transposed yields an RQ-type
    factorization of B, i.e. B = R @ V.T with R upper-trapezoidal.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("matrix must be two-dimensional")

    U, B = householder_reflection(A)
    m, n = B.shape

    C = B[::-1, ::-1].copy()
    Q2, R2 = householder_reflection(C.T)
    R = R2.T[::-1, ::-1].copy()
    V = Q2[::-1, ::-1].copy()

    return U, R, V
