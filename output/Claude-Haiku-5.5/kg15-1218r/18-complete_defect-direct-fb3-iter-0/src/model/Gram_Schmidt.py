"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition A = Q @ R via modified Gram-Schmidt.

    Returns (Q, R) with Q of shape (m, n) and R of shape (n, n).
    Columns that are numerically linearly dependent yield a zero column in Q
    and a zero diagonal entry in R, so A = Q @ R still holds.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = A.shape

    Q = np.zeros((m, n), dtype=float)
    R = np.zeros((n, n), dtype=float)
    V = A.copy()

    scale = max(1.0, float(np.max(np.abs(A)))) if A.size else 1.0
    tol = 1e-12 * scale

    for j in range(n):
        norm = float(np.linalg.norm(V[:, j]))
        R[j, j] = norm
        if norm > tol:
            Q[:, j] = V[:, j] / norm
        else:
            R[j, j] = 0.0
            Q[:, j] = 0.0
        for k in range(j + 1, n):
            R[j, k] = float(np.dot(Q[:, j], V[:, k]))
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
