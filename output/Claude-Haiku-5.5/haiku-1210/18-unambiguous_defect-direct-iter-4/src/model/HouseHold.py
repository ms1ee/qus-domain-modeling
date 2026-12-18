"""QR decomposition via Householder reflections."""

import numpy as np


def householder_reflection(A):
    """Compute A = Q @ R with Q (m x m) orthogonal and R (m x n) upper triangular."""
    R = np.array(A, dtype=float, copy=True)
    if R.ndim != 2:
        raise ValueError("Householder reduction requires a 2-D matrix")
    m, n = R.shape
    Q = np.eye(m)

    for k in range(min(m - 1, n)):
        x = R[k:, k].copy()
        norm_x = float(np.linalg.norm(x))
        if norm_x == 0.0:
            continue
        sign = 1.0 if x[0] >= 0 else -1.0
        v = x.copy()
        v[0] += sign * norm_x  # avoids cancellation
        vv = float(v @ v)
        if vv == 0.0:
            continue
        # Apply H = I - 2 v v^T / (v^T v) to R from the left (rows k:).
        R[k:, :] -= np.outer(2.0 * v / vv, v @ R[k:, :])
        # Accumulate Q = Q H.
        Q[:, k:] -= np.outer((Q[:, k:] @ v) * (2.0 / vv), v)

    R = np.triu(R)
    return Q, R
