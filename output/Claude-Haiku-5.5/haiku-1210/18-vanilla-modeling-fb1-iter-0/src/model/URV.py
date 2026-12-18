"""URV decomposition: A = U @ R @ V.T."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute a URV factorization.

    The matrix is first reduced by a Householder QR decomposition
    A = Q1 @ R1, then R1.T is reduced by a second Householder QR
    decomposition R1.T = Q2 @ R2, which gives R = R2.T (lower-trapezoidal
    structure concentrating the rank in the leading rows/columns).

    Parameters
    ----------
    A : array_like, shape (m, n)

    Returns
    -------
    (U, R, V) : tuple of numpy.ndarray
        U is (m, m) orthogonal, R is (m, n), V is (n, n) orthogonal,
        and A = U @ R @ V.T.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")

    Q1, R1 = householder_reflection(A)      # A = Q1 @ R1
    Q2, R2 = householder_reflection(R1.T)   # R1.T = Q2 @ R2

    U = Q1
    R = R2.T
    V = Q2
    return U, R, V
