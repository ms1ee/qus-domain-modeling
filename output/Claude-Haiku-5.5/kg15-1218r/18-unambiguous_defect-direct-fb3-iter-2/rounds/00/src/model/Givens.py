"""Orthogonal reduction based on Givens rotations."""

import numpy as np


def givens_rotation(A):
    """Compute the full QR factorization A = Q @ R using Givens rotations.

    Parameters
    ----------
    A : array_like, m x n matrix

    Returns
    -------
    (Q, R) : Q is m x m orthogonal, R is m x n upper triangular, A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(n, m)):
        # Zero out the entries below the diagonal in column j, bottom-up.
        for i in range(m - 1, j, -1):
            a = R[i - 1, j]
            b = R[i, j]
            r = np.hypot(a, b)
            if r == 0.0:
                continue
            c = a / r
            s = b / r

            r1 = R[i - 1, :].copy()
            r2 = R[i, :].copy()
            R[i - 1, :] = c * r1 + s * r2
            R[i, :] = -s * r1 + c * r2
            R[i, j] = 0.0

            # Q <- Q G^T
            q1 = Q[:, i - 1].copy()
            q2 = Q[:, i].copy()
            Q[:, i - 1] = c * q1 + s * q2
            Q[:, i] = -s * q1 + c * q2

    R = np.triu(R)
    return Q, R
