"""QR decomposition based on the (modified) Gram-Schmidt process."""
import numpy as np


def gram_schmidt(A):
    """Return (Q, R) with A = Q @ R.

    Q has orthonormal non-zero columns (zero columns for linearly dependent
    input columns), R is upper triangular with shape (n, n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("gram_schmidt requires a 2-D matrix")
    m, n = A.shape
    V = A.copy()
    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    tol = 1e-12 * max(1.0, float(np.linalg.norm(A)))

    for j in range(n):
        v = V[:, j].copy()
        for i in range(j):
            R[i, j] = float(Q[:, i] @ v)
            v -= R[i, j] * Q[:, i]
        norm = float(np.linalg.norm(v))
        if norm > tol:
            R[j, j] = norm
            Q[:, j] = v / norm
        else:
            R[j, j] = 0.0
            Q[:, j] = 0.0

    return Q, R
