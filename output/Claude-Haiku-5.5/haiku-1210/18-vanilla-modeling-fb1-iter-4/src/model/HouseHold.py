"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute the full QR decomposition A = Q @ R using Householder reflections.

    A has shape (m, n). Returns orthogonal Q with shape (m, m) and
    upper trapezoidal R with shape (m, n).
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)
    eps = 1e-14

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * float(np.linalg.norm(x))
        v = x.copy()
        v[0] -= alpha
        nv = float(np.linalg.norm(v))
        if nv < eps:
            continue
        v /= nv
        # Apply H = I - 2 v v^T to rows k: of R.
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        R[k + 1:, k] = 0.0
        # Accumulate Q = Q @ H on columns k:.
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

    return Q, R
