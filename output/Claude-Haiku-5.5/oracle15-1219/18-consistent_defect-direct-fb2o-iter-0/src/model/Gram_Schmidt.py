"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Compute a reduced QR decomposition via modified Gram-Schmidt.

    Returns (Q, R) with A = Q @ R, Q of shape m x k (orthonormal columns
    for non-degenerate columns) and R of shape k x n upper-trapezoidal,
    where k = min(m, n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = A.shape
    k = min(m, n)

    Q = np.zeros((m, k))
    R = np.zeros((k, n))
    V = A.copy()
    scale = max(1.0, float(np.linalg.norm(A)))
    tol = 1e-12 * scale

    for i in range(k):
        norm_v = float(np.linalg.norm(V[:, i]))
        R[i, i] = norm_v
        if norm_v > tol:
            Q[:, i] = V[:, i] / norm_v
        else:
            # Linearly dependent column: leave the orthogonal vector as zero.
            R[i, i] = 0.0
            Q[:, i] = 0.0
        for j in range(i + 1, n):
            R[i, j] = Q[:, i] @ V[:, j]
            V[:, j] -= R[i, j] * Q[:, i]

    return Q, R
