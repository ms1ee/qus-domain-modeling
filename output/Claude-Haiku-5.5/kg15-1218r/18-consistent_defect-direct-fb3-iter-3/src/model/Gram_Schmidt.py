"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition A = Q @ R.

    Parameters
    ----------
    A : array_like
        Matrix of shape (m, n) with m >= n and linearly independent columns.

    Returns
    -------
    (Q, R) : tuple of numpy.ndarray
        Q has shape (m, n) with orthonormal columns, R is (n, n) upper
        triangular.
    """
    A = np.array(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt requires a matrix with rows >= columns")

    Q = np.zeros((m, n))
    R = np.zeros((n, n))

    for j in range(n):
        v = A[:, j].copy()
        for i in range(j):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]
        norm_v = np.linalg.norm(v)
        if norm_v < 1e-12:
            raise ValueError("matrix columns are linearly dependent")
        R[j, j] = norm_v
        Q[:, j] = v / norm_v

    return Q, R
