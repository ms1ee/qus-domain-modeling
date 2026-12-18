"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute a full QR decomposition of A using Householder reflections.

    Args:
        A: matrix of shape (m, n).

    Returns:
        (Q, R) with Q orthogonal of shape (m, m), R of shape (m, n)
        upper triangular, such that A = Q @ R.

    Raises:
        ValueError: if A is not 2-D.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError(f"Householder reduction requires a 2-D matrix, got ndim={R.ndim}.")
    m, n = R.shape
    Q = np.eye(m, dtype=float)

    for k in range(min(n, m - 1)):
        x = R[k:, k].copy()
        norm_x = float(np.linalg.norm(x))
        if norm_x == 0.0:
            continue
        alpha = -norm_x if x[0] >= 0 else norm_x
        v = x
        v[0] -= alpha
        v_norm = float(np.linalg.norm(v))
        if v_norm == 0.0:
            continue
        v /= v_norm

        # R <- H R, with H = I - 2 v v^T acting on rows k..m-1
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        # Q <- Q H (H is symmetric)
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

    R = np.triu(R)
    return Q, R
