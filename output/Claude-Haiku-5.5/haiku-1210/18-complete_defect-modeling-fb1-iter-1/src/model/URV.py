"""URV decomposition: A = U @ R @ V.T."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Return (U, R, V) with A = U @ R @ V.T.

    U (m x m) and V (n x n) are orthogonal. R (m x n) is upper trapezoidal.
    Computed as a QR factorization of A followed by an RQ factorization of
    the resulting triangular factor (realized through a QR of the flipped
    transpose).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV decomposition requires a 2-D matrix")
    m, n = A.shape

    # Step 1: A = U1 @ M, with M upper trapezoidal (m x n).
    U, M = householder_reflection(A)

    # Step 2: M^T = V @ L with L lower trapezoidal (n x m), via flipped QR.
    Jn = np.arange(n)[::-1]
    Jm = np.arange(m)[::-1]
    X = M.T[np.ix_(Jn, Jm)]
    Qs, Rs = householder_reflection(X)
    V = Qs[Jn, :][:, Jn]
    L = Rs[np.ix_(Jn, Jm)]

    # M = L.T @ V.T, so R = L.T is upper trapezoidal.
    R = L.T
    return U, R, V
