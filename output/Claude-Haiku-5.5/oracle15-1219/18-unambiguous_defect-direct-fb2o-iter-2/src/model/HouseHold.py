"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute the full QR factorization A = Q @ R using Householder reflections.

    Returns (Q, R) where Q is m x m orthogonal and R is m x n upper trapezoidal.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix.")
    m, n = R.shape
    Q = np.eye(m)
    eps = np.finfo(float).eps

    for k in range(min(m - 1, n)):
        x = R[k:, k]
        s = 1.0 if x[0] >= 0 else -1.0
        alpha = -s * np.linalg.norm(x)
        v = x.copy()
        v[0] -= alpha
        vn = np.linalg.norm(v)
        if vn < eps:
            continue
        v /= vn
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0
    return Q, R
