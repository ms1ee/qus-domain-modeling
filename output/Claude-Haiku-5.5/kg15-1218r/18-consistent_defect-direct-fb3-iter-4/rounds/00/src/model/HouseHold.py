"""Orthogonal reduction based on Householder reflections."""

import numpy as np

_EPS = 1e-15


def householder_reflection(A):
    """Full QR decomposition of A (m x n) via Householder reflections.

    Returns (Q, R) with Q orthogonal (m x m), R upper trapezoidal (m x n),
    such that A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for j in range(min(m - 1, n)):
        x = R[j:, j].copy()
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * np.linalg.norm(x)
        v = x.copy()
        v[0] -= alpha
        nv = np.linalg.norm(v)
        if nv < _EPS:
            continue
        v /= nv
        # R := H R with H = I - 2 v v^T acting on rows j..m-1
        R[j:, :] -= 2.0 * np.outer(v, v @ R[j:, :])
        # Q := Q H
        Q[:, j:] -= 2.0 * np.outer(Q[:, j:] @ v, v)
        R[j + 1:, j] = 0.0

    R = np.triu(R)
    return Q, R
