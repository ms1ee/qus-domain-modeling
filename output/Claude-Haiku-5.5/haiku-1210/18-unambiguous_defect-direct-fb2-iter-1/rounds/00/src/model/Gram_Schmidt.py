"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Reduced QR decomposition A = Q @ R via modified Gram-Schmidt.

    Requires A to have full column rank and at least as many rows as columns.

    Returns
    -------
    Q : ndarray, shape (m, n) with orthonormal columns
    R : ndarray, shape (n, n) upper triangular
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns (got %d x %d)" % (m, n))

    Q = np.zeros((m, n), dtype=float)
    R = np.zeros((n, n), dtype=float)
    tol = 1e-12

    for j in range(n):
        v = A[:, j].copy()
        for i in range(j):
            R[i, j] = np.dot(Q[:, i], v)
            v -= R[i, j] * Q[:, i]
        norm = np.linalg.norm(v)
        if norm < tol:
            raise ValueError("columns are linearly dependent (column %d)" % j)
        R[j, j] = norm
        Q[:, j] = v / norm

    return Q, R
