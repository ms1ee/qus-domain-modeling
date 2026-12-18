"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np

_EPS = 1e-12


def gram_schmidt(A):
    """Reduced QR decomposition of A (m x n, m >= n) via modified Gram-Schmidt.

    Returns (Q, R) with Q of shape (m, n) having orthonormal columns (zero
    columns where A is numerically rank deficient) and R upper triangular
    (n x n), such that A = Q @ R.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("QR decomposition requires a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns")

    Q = A.copy()
    R = np.zeros((n, n))
    for j in range(n):
        norm = np.linalg.norm(Q[:, j])
        R[j, j] = norm
        if norm > _EPS:
            Q[:, j] /= norm
        else:
            Q[:, j] = 0.0
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ Q[:, k]
            Q[:, k] -= R[j, k] * Q[:, j]
    return Q, R
