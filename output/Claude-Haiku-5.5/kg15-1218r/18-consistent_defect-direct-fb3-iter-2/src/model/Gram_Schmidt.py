"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Reduced QR decomposition A = Q R via modified Gram-Schmidt.

    Parameters
    ----------
    A : array_like, shape (m, n) with m >= n and linearly independent columns

    Returns
    -------
    Q : ndarray, shape (m, n) with orthonormal columns
    R : ndarray, shape (n, n) upper triangular
    """
    V = np.array(A, dtype=float, copy=True)
    if V.ndim != 2:
        raise ValueError("matrix must be two-dimensional")
    m, n = V.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns")

    scale = max(1.0, float(np.linalg.norm(V)))
    tol = 1e-12 * scale

    Q = np.zeros((m, n), dtype=float)
    R = np.zeros((n, n), dtype=float)

    for j in range(n):
        norm_vj = float(np.linalg.norm(V[:, j]))
        if norm_vj <= tol:
            raise ValueError("columns of A are linearly dependent; "
                             "Gram-Schmidt QR is not defined")
        R[j, j] = norm_vj
        Q[:, j] = V[:, j] / norm_vj
        for k in range(j + 1, n):
            R[j, k] = float(Q[:, j] @ V[:, k])
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
