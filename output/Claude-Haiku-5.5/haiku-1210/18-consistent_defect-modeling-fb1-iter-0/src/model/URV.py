"""URV decomposition: A = U @ R @ V.T with U and V orthogonal and R triangular."""

import numpy as np

from .HouseHold import householder_reflection


def URV_factorization(A):
    """Return (U, R, V) such that A = U @ R @ V.T.

    U (m x m) and V (n x n) are orthogonal. R (m x n) is lower-triangular-like
    in its leading block, obtained by a QR decomposition of A followed by a QR
    decomposition of the transpose of the resulting triangular factor.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV_factorization expects a 2-D matrix")

    # A = U @ R0, with R0 upper triangular.
    U, R0 = householder_reflection(A)
    # R0^T = V @ Rt, so R0 = Rt^T @ V^T.
    V, Rt = householder_reflection(R0.T)
    R = Rt.T
    return U, R, V
