"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute the full QR decomposition A = Q @ R using Householder reflections.

    Parameters
    ----------
    A : array_like
        Matrix of shape (m, n).

    Returns
    -------
    (Q, R) : tuple of numpy.ndarray
        Q is (m, m) orthogonal, R is (m, n) upper triangular, A == Q @ R.
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix")
    m, n = A.shape

    R = A.copy()
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k]
        norm_x = np.linalg.norm(x)
        if norm_x == 0.0:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * norm_x
        v = x.copy()
        v[0] -= alpha
        norm_v = np.linalg.norm(v)
        if norm_v == 0.0:
            continue
        v /= norm_v

        # R <- H R, where H = I - 2 v v^T acts on rows k..m-1.
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        # Q <- Q H, accumulating the reflections.
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
        R[k + 1:, k] = 0.0

    return Q, R
