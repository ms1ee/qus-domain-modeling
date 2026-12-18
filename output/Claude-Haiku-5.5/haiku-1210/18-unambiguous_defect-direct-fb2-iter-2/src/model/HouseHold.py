"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute the full QR decomposition A = Q @ R using Householder reflections.

    Returns Q (m x m, orthogonal) and R (m x n, upper trapezoidal).
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("householder_reflection expects a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(n, m - 1)):
        x = R[k:, k]
        norm_x = float(np.linalg.norm(x))
        if norm_x == 0.0:
            continue
        x0 = x[0]
        sign = 1.0 if x0 >= 0 else -1.0
        alpha = -sign * norm_x
        v = x.copy()
        v[0] -= alpha
        vv = float(v @ v)
        if vv <= 1e-300:
            continue
        # Apply H = I - 2 v v^T / (v^T v) to the trailing block of R.
        R[k:, :] -= np.outer(2.0 * v / vv, v @ R[k:, :])
        # Accumulate Q = Q @ H.
        Q[:, k:] -= np.outer(Q[:, k:] @ v, 2.0 * v / vv)
        R[k + 1:, k] = 0.0

    R = np.triu(R)
    return Q, R
