"""QR decomposition via Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute the full QR decomposition using Householder reflections.

    Returns (Q, R) with A = Q @ R, where Q is orthogonal (m x m) and
    R is upper-triangular (m x n).
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("input must be a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    steps = min(m - 1, n) if m > 1 else 0
    for k in range(steps):
        x = R[k:, k]
        normx = float(np.linalg.norm(x))
        if normx == 0.0:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * normx
        v = x.copy()
        v[0] -= alpha
        vnorm = float(np.linalg.norm(v))
        if vnorm == 0.0:
            continue
        v /= vnorm

        # R <- H R on the active block, H = I - 2 v v^T.
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        # Q <- Q H on the active block.
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    return Q, np.triu(R)
