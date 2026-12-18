"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def _householder_qr(A):
    """Compute a full Householder QR factorization A = Q @ R.

    Q is m x m orthogonal, R is m x n upper trapezoidal.
    """
    R = np.array(A, dtype=float, copy=True)
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k]
        norm_x = float(np.linalg.norm(x))
        if norm_x == 0.0:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * norm_x
        v = x.copy()
        v[0] -= alpha
        vnorm = float(np.linalg.norm(v))
        if vnorm == 0.0:
            continue
        v /= vnorm
        # Apply H = I - 2 v v^T from the left to R, and accumulate Q = Q @ H.
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    return Q, R


def householder_reflection(A):
    """Return (Q, R) with A = Q @ R, using Householder reflections."""
    A = np.asarray(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix.")
    return _householder_qr(A)
