"""Orthogonal reduction based on Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Compute the full QR decomposition of A (m x n) using Givens rotations.

    Returns (Q, R) with Q orthogonal of shape (m, m), R upper triangular of
    shape (m, n), and A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(n):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[i - 1, j]
            r = math.hypot(a, b)
            c = a / r
            s = b / r
            G = np.array([[c, s], [-s, c]])

            # Apply rotation to rows i-1 and i of R.
            R[[i - 1, i], :] = G @ R[[i - 1, i], :]
            R[i, j] = 0.0

            # Accumulate Q <- Q G^T.
            col_prev = Q[:, i - 1].copy()
            col_curr = Q[:, i].copy()
            Q[:, i - 1] = c * col_prev + s * col_curr
            Q[:, i] = -s * col_prev + c * col_curr

    R = np.triu(R)
    return Q, R
