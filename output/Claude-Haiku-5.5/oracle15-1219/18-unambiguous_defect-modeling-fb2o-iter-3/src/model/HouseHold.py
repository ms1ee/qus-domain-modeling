"""Orthogonal reduction based on Householder reflections."""

import numpy as np

_EPS = 1e-12


def householder_reflection(A):
    """
    Compute a full QR decomposition using Householder reflections.

    Returns (Q, R) with A = Q @ R, where Q is m x m orthogonal and
    R is m x n upper triangular.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Matrix must be two-dimensional.")

    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        norm_x = np.linalg.norm(x)
        if norm_x < _EPS:
            continue
        alpha = -norm_x if x[0] >= 0 else norm_x
        v = x
        v[0] -= alpha
        nv = np.linalg.norm(v)
        if nv < _EPS:
            continue
        v /= nv
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

    R = np.triu(R)
    return Q, R
