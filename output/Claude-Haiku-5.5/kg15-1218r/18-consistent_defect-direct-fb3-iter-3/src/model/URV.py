"""URV decomposition: A = U @ R @ V.T with R lower triangular."""

import numpy as np

from model.HouseHold import householder_reflection


def URV_factorization(A):
    """Compute the URV decomposition A = U @ R @ V.T.

    The factorization is obtained by a QR decomposition of A followed by a
    QR decomposition of the transpose of the resulting upper triangular
    factor. U and V are orthogonal and R is lower triangular (rank revealing
    structure for the leading block).

    Parameters
    ----------
    A : array_like
        Matrix of shape (m, n).

    Returns
    -------
    (U, R, V) : tuple of numpy.ndarray
        U is (m, m), R is (m, n) lower triangular, V is (n, n), and
        A == U @ R @ V.T.
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("URV factorization requires a 2-D matrix")

    # A = Q1 R1
    U, R1 = householder_reflection(A)
    # R1^T = Q2 R2  ->  R1 = R2^T Q2^T
    Q2, R2 = householder_reflection(R1.T)
    V = Q2
    R = R2.T
    return U, R, V
