"""URV decomposition: A = U @ R @ V.T with U, V orthogonal and R upper trapezoidal."""

import numpy as np

from .HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV factorization A = U @ R @ V.T.

    Method: a Householder QR of A gives A = Q1 @ R1. A second Householder QR
    of R1.T gives R1.T = Qp @ Rp, i.e. R1 = Rp.T @ Qp.T. The exchange
    (flip) matrices reverse the triangular structure so that the middle
    factor R is upper triangular (upper trapezoidal for non-square A).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a two-dimensional matrix")
    m, n = A.shape

    Q1, R1 = householder_reflection(A)
    Qp, Rp = householder_reflection(R1.T)

    Jm = np.eye(m)[::-1]
    Jn = np.eye(n)[::-1]

    R = Rp.T[::-1, ::-1]
    U = Q1 @ Jm
    V = Qp @ Jn
    return U, np.array(R, dtype=float), V
