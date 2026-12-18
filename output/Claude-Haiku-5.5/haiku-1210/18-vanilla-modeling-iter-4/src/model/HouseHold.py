"""QR decomposition based on Householder reflections."""

import numpy as np


def _householder_qr(A):
    """Full Householder QR: returns Q (m x m, orthogonal) and R (m x n) with A = Q @ R."""
    R = np.array(A, dtype=float, copy=True)
    m, n = R.shape
    Q = np.eye(m)
    eps = 1e-14

    for j in range(min(m - 1, n)):
        x = R[j:, j]
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * np.linalg.norm(x)
        v = x.copy()
        v[0] -= alpha
        vnorm = np.linalg.norm(v)
        if vnorm < eps:
            continue
        v /= vnorm
        # R <- H R with H = I - 2 v v^T acting on rows j..m-1
        R[j:, :] -= 2.0 * np.outer(v, v @ R[j:, :])
        # Q <- Q H
        Q[:, j:] -= 2.0 * np.outer(Q[:, j:] @ v, v)
        R[j + 1:, j] = 0.0
    return Q, R


def householder_reflection(A):
    """Compute A = Q @ R with Q orthogonal (m x m) and R upper trapezoidal (m x n)."""
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Input must be a 2-D matrix.")
    return _householder_qr(A)
