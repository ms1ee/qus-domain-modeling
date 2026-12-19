"""Orthogonal reduction based on Householder reflections."""

import numpy as np


def householder_step(R, Q, k):
    """Apply one Householder reflection zeroing R[k+1:, k].

    R and Q are modified in place. The reflection H is applied as
    R <- H R and Q <- Q H, so that A = Q @ R is preserved.
    """
    x = R[k:, k].copy()
    norm_x = float(np.linalg.norm(x))
    if norm_x == 0.0 or float(np.linalg.norm(x[1:])) == 0.0:
        R[k + 1:, k] = 0.0
        return

    alpha = -np.copysign(norm_x, x[0])
    v = x
    v[0] -= alpha
    v /= np.linalg.norm(v)

    R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
    Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)
    R[k + 1:, k] = 0.0


def householder_qr(A):
    """Full QR decomposition via Householder reflections.

    Returns (Q, R) with Q of shape (m, m) orthogonal, R of shape (m, n)
    upper trapezoidal, and A = Q @ R.
    """
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Householder QR requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m, dtype=float)
    for k in range(min(m, n)):
        householder_step(R, Q, k)
    return Q, R


def householder_reflection(A):
    """Return (Q, R) with A = Q @ R, Q orthogonal (m x m), R upper trapezoidal."""
    return householder_qr(A)
