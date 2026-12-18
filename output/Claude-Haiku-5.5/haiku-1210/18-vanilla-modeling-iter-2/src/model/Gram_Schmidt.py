"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""
import numpy as np


def gram_schmidt(A):
    """Reduced QR decomposition A = Q @ R via modified Gram-Schmidt.

    A must be m x n with m >= n and linearly independent columns.
    Returns (Q, R) with Q of shape m x n and R upper triangular n x n.
    """
    M = np.array(A, dtype=float)
    if M.ndim != 2:
        raise ValueError("matrix must be 2-D")
    if M.size == 0:
        raise ValueError("matrix must be non-empty")
    m, n = M.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns")

    V = M.copy()
    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    for j in range(n):
        original_norm = np.linalg.norm(M[:, j])
        R[j, j] = np.linalg.norm(V[:, j])
        if R[j, j] <= 1e-12 * max(1.0, original_norm):
            raise ValueError("columns are linearly dependent; Gram-Schmidt QR fails")
        Q[:, j] = V[:, j] / R[j, j]
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]
    return Q, R
