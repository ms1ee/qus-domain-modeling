"""Orthogonal reduction based on Householder reflections."""
import numpy as np


def householder_reflection(A):
    """Full QR decomposition A = Q @ R via Householder reflections.

    Returns (Q, R) with Q orthogonal m x m and R upper triangular m x n.
    """
    R = np.array(A, dtype=float)
    if R.ndim != 2:
        raise ValueError("matrix must be 2-D")
    if R.size == 0:
        raise ValueError("matrix must be non-empty")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        norm_x = np.linalg.norm(x)
        if norm_x == 0.0:
            continue
        alpha = -norm_x if x[0] >= 0 else norm_x
        v = x
        v[0] -= alpha
        norm_v = np.linalg.norm(v)
        if norm_v == 0.0:
            continue
        v = v / norm_v
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

    return Q, np.triu(R)
