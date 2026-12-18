"""Orthogonal reduction via Givens rotations."""

import math

import numpy as np


def givens_rotation(A):
    """Full QR decomposition A = Q R using Givens rotations.

    Parameters
    ----------
    A : array_like, shape (m, n)

    Returns
    -------
    (Q, R) : Q shape (m, m) orthogonal, R shape (m, n) upper triangular.
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("Givens reduction requires a 2-D matrix")
    m, n = A.shape

    R = A.copy()
    Qt = np.eye(m)  # accumulates G_k ... G_1 so that Q = Qt^T

    for j in range(min(m, n)):
        for i in range(j + 1, m):
            b = R[i, j]
            if b == 0.0:
                continue
            a = R[j, j]
            r = math.hypot(a, b)
            c = a / r
            s = b / r
            # Rotate rows j and i to zero out R[i, j].
            row_j = R[j, :].copy()
            row_i = R[i, :].copy()
            R[j, :] = c * row_j + s * row_i
            R[i, :] = -s * row_j + c * row_i
            R[i, j] = 0.0

            qj = Qt[j, :].copy()
            qi = Qt[i, :].copy()
            Qt[j, :] = c * qj + s * qi
            Qt[i, :] = -s * qj + c * qi

    return Qt.T, R
