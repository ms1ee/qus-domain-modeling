"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Compute A = Q @ R with Q having orthonormal columns.

    Parameters
    ----------
    A : array_like, shape (m, n) with m >= n and linearly independent columns

    Returns
    -------
    (Q, R) : Q of shape (m, n), R upper triangular of shape (n, n)
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("gram_schmidt requires a two-dimensional matrix")
    m, n = A.shape
    if m < n:
        raise ValueError(
            "Gram-Schmidt QR requires a matrix with at least as many rows as columns"
        )

    eps = np.finfo(float).eps
    scale = max(1.0, float(np.max(np.abs(A))))
    tol = max(m, n) * eps * scale

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()

    for j in range(n):
        norm_vj = np.linalg.norm(V[:, j])
        if norm_vj <= tol:
            raise ValueError(
                "matrix columns are linearly dependent; "
                "Gram-Schmidt QR requires full column rank"
            )
        R[j, j] = norm_vj
        Q[:, j] = V[:, j] / norm_vj
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
