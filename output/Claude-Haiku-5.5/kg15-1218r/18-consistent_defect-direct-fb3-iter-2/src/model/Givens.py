"""QR decomposition based on Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Full QR decomposition A = Q R using Givens rotations.

    Parameters
    ----------
    A : array_like, shape (m, n)

    Returns
    -------
    Q : ndarray, shape (m, m), orthogonal
    R : ndarray, shape (m, n), upper triangular
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = R.shape
    Q = np.eye(m, dtype=float)

    for j in range(min(m - 1, n)):
        # Zero out entries below the diagonal, bottom to top.
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[i - 1, j]
            r = math.hypot(a, b)
            c = a / r
            s = b / r

            # Row update: G = [[c, s], [-s, c]] on rows (i-1, i)
            row_prev = R[i - 1, :].copy()
            row_curr = R[i, :].copy()
            R[i - 1, :] = c * row_prev + s * row_curr
            R[i, :] = -s * row_prev + c * row_curr
            R[i, j] = 0.0

            # Accumulate Q <- Q G^T on columns (i-1, i)
            col_prev = Q[:, i - 1].copy()
            col_curr = Q[:, i].copy()
            Q[:, i - 1] = c * col_prev + s * col_curr
            Q[:, i] = -s * col_prev + c * col_curr

    return Q, R
