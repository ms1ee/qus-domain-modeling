"""Orthogonal reduction via Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute the full QR decomposition A = Q @ R with Householder reflections.

    Returns:
        (Q, R): Q is m x m orthogonal, R is m x n upper triangular.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k]
        norm_x = float(np.linalg.norm(x))
        if norm_x == 0.0:
            continue
        s = 1.0 if x[0] >= 0 else -1.0
        alpha = -s * norm_x
        v = x.copy()
        v[0] -= alpha
        vv = float(v @ v)
        if vv == 0.0:
            continue
        # H = I - 2 v v^T / (v^T v) applied to rows k.. of R and columns k.. of Q.
        R[k:, :] -= np.outer(2.0 * v / vv, v @ R[k:, :])
        Q[:, k:] -= np.outer(Q[:, k:] @ v, 2.0 * v / vv)
        R[k + 1:, k] = 0.0

    R = np.triu(R)
    return Q, R
