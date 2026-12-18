"""Orthogonal reduction based on Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Compute the full QR decomposition A = Q @ R using Givens rotations.

    Parameters
    ----------
    A : array_like
        Matrix of shape (m, n).

    Returns
    -------
    (Q, R) : tuple of numpy.ndarray
        Q is (m, m) orthogonal, R is (m, n) upper triangular, A == Q @ R.
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix")
    m, n = A.shape

    R = A.copy()
    Q = np.eye(m)

    for j in range(n):
        for i in range(m - 1, j, -1):
            a = R[j, j]
            b = R[i, j]
            if b == 0.0:
                continue
            r = math.hypot(a, b)
            c = a / r
            s = b / r
            # Apply G = [[c, s], [-s, c]] to rows j and i of R.
            row_j = R[j, :].copy()
            row_i = R[i, :].copy()
            R[j, :] = c * row_j + s * row_i
            R[i, :] = -s * row_j + c * row_i
            R[i, j] = 0.0
            # Accumulate Q <- Q G^T on columns j and i.
            col_j = Q[:, j].copy()
            col_i = Q[:, i].copy()
            Q[:, j] = c * col_j + s * col_i
            Q[:, i] = -s * col_j + c * col_i

    return Q, R
