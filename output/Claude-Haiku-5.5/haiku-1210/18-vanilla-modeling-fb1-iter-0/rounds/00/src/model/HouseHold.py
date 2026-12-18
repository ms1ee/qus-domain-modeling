"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute a full QR decomposition using Householder reflections.

    Parameters
    ----------
    A : array_like, shape (m, n)

    Returns
    -------
    (Q, R) : tuple of numpy.ndarray
        Q is (m, m) orthogonal, R is (m, n) upper triangular, A = Q @ R.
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
        norm_v = float(np.linalg.norm(v))
        if norm_v == 0.0:
            continue
        v /= norm_v

        # R <- H R with H = I - 2 v v^T acting on rows k:
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        R[k + 1:, k] = 0.0
        # Q <- Q H on columns k:
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

    return Q, R
