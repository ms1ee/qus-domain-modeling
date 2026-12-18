"""Orthogonal reduction via Givens rotations."""

import numpy as np


def givens_rotation(A):
    """Full QR decomposition A = Q @ R using Givens rotations.

    Parameters
    ----------
    A : array_like, shape (m, n)

    Returns
    -------
    Q : ndarray, shape (m, m)   orthogonal
    R : ndarray, shape (m, n)   upper trapezoidal
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("givens_rotation expects a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(m, n)):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[j, j]
            r = np.hypot(a, b)
            c = a / r
            s = b / r
            # Apply rotation G = [[c, s], [-s, c]] to rows j and i of R
            row_j = R[j, :].copy()
            row_i = R[i, :].copy()
            R[j, :] = c * row_j + s * row_i
            R[i, :] = -s * row_j + c * row_i
            R[i, j] = 0.0
            # Accumulate Q := Q G^T on columns j and i
            col_j = Q[:, j].copy()
            col_i = Q[:, i].copy()
            Q[:, j] = c * col_j + s * col_i
            Q[:, i] = -s * col_j + c * col_i

    return Q, R
