"""Orthogonal reduction based on Householder reflections."""
import numpy as np

_EPS = 1e-12


def householder_reflection(A):
    """Compute A = Q @ R with Q orthogonal (m x m) and R upper-triangular (m x n)."""
    R = np.array(A, dtype=float)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        sign = 1.0 if x[0] >= 0 else -1.0
        alpha = -sign * np.linalg.norm(x)
        v = x.copy()
        v[0] -= alpha
        vnorm = np.linalg.norm(v)
        if vnorm < _EPS:
            continue
        v /= vnorm
        # Apply H = I - 2 v v^T to the trailing rows of R.
        R[k:, :] -= 2.0 * np.outer(v, v @ R[k:, :])
        # Accumulate Q = Q @ H.
        Q[:, k:] -= 2.0 * np.outer(Q[:, k:] @ v, v)

    R = np.triu(R)
    return Q, R
