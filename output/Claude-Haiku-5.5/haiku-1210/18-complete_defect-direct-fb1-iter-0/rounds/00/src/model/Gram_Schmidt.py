"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute a QR factorization of A using modified Gram-Schmidt.

    Returns (Q, R) with A = Q @ R, where Q is m x n with orthonormal
    columns (zero columns where A is linearly dependent) and R is n x n
    upper triangular.
    """
    Q = np.array(A, dtype=float, copy=True)
    if Q.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = Q.shape
    R = np.zeros((n, n), dtype=float)
    scale = max(1.0, float(np.max(np.abs(Q)))) if Q.size else 1.0
    eps = 1e-12 * scale

    for j in range(n):
        norm = np.linalg.norm(Q[:, j])
        R[j, j] = norm
        if norm > eps:
            Q[:, j] /= norm
        else:
            R[j, j] = 0.0
            Q[:, j] = 0.0
        for k in range(j + 1, n):
            proj = float(np.dot(Q[:, j], Q[:, k]))
            R[j, k] = proj
            Q[:, k] -= proj * Q[:, j]

    return Q, R
