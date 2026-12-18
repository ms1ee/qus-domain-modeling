"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute the full QR decomposition A = Q @ R using Householder reflections.

    Parameters
    ----------
    A : array_like, matrix (m x n)

    Returns
    -------
    (Q, R) : Q is m x m orthogonal, R is m x n upper triangular, A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("householder_reflection requires a 2-D matrix")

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
        norm_v = float(np.linalg.norm(v))
        if norm_v == 0.0:
            continue
        v /= norm_v

        # Apply H = I - 2 v v^T to the trailing part of R (from the left).
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        R[k + 1:, k] = 0.0
        # Accumulate Q = H1 H2 ... Hk.
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

    return Q, R
