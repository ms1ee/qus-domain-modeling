import numpy as np


def gram_schmidt(A):
    """QR decomposition via the (modified) Gram-Schmidt process.

    For an m x n matrix with m >= n, returns the reduced factors (Q, R) with
    Q of shape m x n having orthonormal columns, R upper triangular n x n,
    and A = Q @ R.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires a matrix with rows >= columns")

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    eps = 1e-12
    scale = max(1.0, float(np.max(np.abs(A))) if A.size else 1.0)

    for j in range(n):
        v = A[:, j].copy()
        for i in range(j):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]
        norm_v = np.linalg.norm(v)
        if norm_v <= eps * scale:
            raise ValueError(
                "Gram-Schmidt failed: matrix columns are linearly dependent"
            )
        R[j, j] = norm_v
        Q[:, j] = v / norm_v

    return Q, R
