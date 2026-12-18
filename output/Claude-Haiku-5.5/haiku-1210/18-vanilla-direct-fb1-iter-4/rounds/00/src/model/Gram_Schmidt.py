"""QR decomposition via modified Gram-Schmidt orthogonalization."""
import numpy as np


def gram_schmidt(A):
    """Return (Q, R) with A = Q @ R.

    Q is m x n with orthonormal columns, R is n x n upper triangular.
    Requires m >= n and linearly independent columns.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires a matrix with rows >= columns")

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    for j in range(n):
        v = A[:, j].copy()
        col_norm = np.linalg.norm(A[:, j])
        for i in range(j):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]
        norm = np.linalg.norm(v)
        if norm <= 1e-12 * max(1.0, col_norm):
            raise ValueError("columns are linearly dependent; QR (Gram-Schmidt) is undefined")
        R[j, j] = norm
        Q[:, j] = v / norm
    return Q, R
