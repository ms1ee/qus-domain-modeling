"""URV decomposition: A = U @ R @ V.T with U and V orthogonal and R triangular."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV factorization A = U @ R @ V.T.

    U (m x m) and V (n x n) are orthogonal and R (m x n) is lower triangular.
    Computed as a QR factorization of A followed by a QR factorization of the
    transpose of the triangular factor.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")

    # A = U @ R1, with R1 upper triangular (m x n).
    U, R1 = householder_reflection(A)
    # R1.T = V @ R2  =>  R1 = R2.T @ V.T.
    V, R2 = householder_reflection(R1.T)
    R = R2.T
    return U, R, V
