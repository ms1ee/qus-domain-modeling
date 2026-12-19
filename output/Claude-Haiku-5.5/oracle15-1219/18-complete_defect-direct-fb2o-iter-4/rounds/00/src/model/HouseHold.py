"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute the full QR decomposition of A using Householder reflections.

    Returns (Q, R) with A = Q @ R, where Q is m x m orthogonal and
    R is m x n upper triangular.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = R.shape
    Q = np.eye(m, dtype=float)
    eps = 1e-14

    for j in range(min(m, n)):
        x = R[j:, j].copy()
        s = 1.0 if x[0] >= 0 else -1.0
        alpha = -s * float(np.linalg.norm(x))
        v = x.copy()
        v[0] -= alpha
        nv = float(np.linalg.norm(v))
        if nv < eps:
            R[j + 1:, j] = 0.0
            continue
        v /= nv
        R[j:, :] -= 2.0 * np.outer(v, v @ R[j:, :])
        Q[:, j:] -= 2.0 * np.outer(Q[:, j:] @ v, v)
        R[j + 1:, j] = 0.0

    R = np.triu(R)
    return Q, R
