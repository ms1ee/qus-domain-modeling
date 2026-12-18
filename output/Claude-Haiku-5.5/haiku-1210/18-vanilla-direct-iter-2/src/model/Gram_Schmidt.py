"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Reduced QR decomposition A = Q @ R via modified Gram-Schmidt.

    Returns:
        Q: (m, n) with orthonormal columns (zero columns for linearly dependent inputs)
        R: (n, n) upper triangular
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("gram_schmidt expects a 2-D matrix.")
    m, n = A.shape
    V = A.copy()
    Q = np.zeros((m, n), dtype=float)
    R = np.zeros((n, n), dtype=float)

    eps = np.finfo(float).eps
    scale = max(1.0, float(np.max(np.linalg.norm(A, axis=0))) if n > 0 else 1.0)
    tol = eps * max(m, n) * scale

    for j in range(n):
        norm = float(np.linalg.norm(V[:, j]))
        R[j, j] = norm
        if norm > tol:
            Q[:, j] = V[:, j] / norm
        else:
            R[j, j] = 0.0
            Q[:, j] = 0.0
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
