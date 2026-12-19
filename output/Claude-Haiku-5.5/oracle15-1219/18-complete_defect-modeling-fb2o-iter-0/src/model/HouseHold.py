"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute the full QR decomposition using Householder reflections.

    For an m x n matrix A, returns (Q, R) with Q m x m orthogonal,
    R m x n upper-triangular, and A = Q @ R.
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
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * norm_x
        v = x.copy()
        v[0] -= alpha
        vnorm = float(np.linalg.norm(v))
        if vnorm == 0.0:
            continue
        v /= vnorm

        # Apply H = I - 2 v v^T from the left to R and from the right to Q.
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

    R[np.abs(R) < 1e-15] = 0.0
    tril_idx = np.tril_indices(m, -1, n)
    R[tril_idx] = 0.0
    return Q, R
