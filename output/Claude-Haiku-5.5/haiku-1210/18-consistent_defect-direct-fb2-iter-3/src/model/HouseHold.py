"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def _as_float_matrix(A):
    arr = np.array(A, dtype=float)
    if arr.ndim != 2:
        raise ValueError("input must be a 2-D matrix")
    return arr


def householder_reflection(A):
    """Compute the full QR decomposition A = Q @ R using Householder reflections.

    Returns:
        Q: (m, m) orthogonal matrix
        R: (m, n) upper-triangular matrix
    """
    R = _as_float_matrix(A).copy()
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        nx = np.linalg.norm(x)
        if nx == 0.0:
            continue
        alpha = -np.copysign(nx, x[0])
        v = x.copy()
        v[0] -= alpha
        vn = np.linalg.norm(v)
        if vn == 0.0:
            continue
        v /= vn
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

    R = np.triu(R)
    return Q, R
