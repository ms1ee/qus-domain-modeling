"""Orthogonal reduction based on Givens rotations."""

import math

import numpy as np


def _as_float_matrix(A):
    arr = np.array(A, dtype=float)
    if arr.ndim != 2:
        raise ValueError("input must be a 2-D matrix")
    return arr


def givens_rotation(A):
    """Compute the full QR decomposition A = Q @ R using Givens rotations.

    Returns:
        Q: (m, m) orthogonal matrix
        R: (m, n) upper-triangular matrix
    """
    R = _as_float_matrix(A).copy()
    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(n, m - 1)):
        for i in range(m - 1, j, -1):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[j, j]
            r = math.hypot(a, b)
            c = a / r
            s = b / r
            # Apply rotation G to rows j and i of R
            row_j = R[j, :].copy()
            R[j, :] = c * row_j + s * R[i, :]
            R[i, :] = -s * row_j + c * R[i, :]
            R[i, j] = 0.0
            # Accumulate Q = Q @ G^T on columns j and i
            col_j = Q[:, j].copy()
            Q[:, j] = c * col_j + s * Q[:, i]
            Q[:, i] = -s * col_j + c * Q[:, i]

    R = np.triu(R)
    return Q, R
