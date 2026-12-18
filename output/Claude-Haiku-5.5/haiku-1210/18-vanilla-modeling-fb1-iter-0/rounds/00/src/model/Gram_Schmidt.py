"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition using modified Gram-Schmidt.

    Parameters
    ----------
    A : array_like, shape (m, n), with m >= n

    Returns
    -------
    (Q, R) : tuple of numpy.ndarray
        Q is (m, n) with orthonormal columns (zero columns where A is
        linearly dependent), R is (n, n) upper triangular, and A = Q @ R.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns")

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    scale = max(1.0, float(np.linalg.norm(A)))
    tol = 1e-12 * scale

    for j in range(n):
        v = A[:, j].copy()
        for i in range(j):
            R[i, j] = Q[:, i] @ v
            v -= R[i, j] * Q[:, i]
        norm_v = float(np.linalg.norm(v))
        R[j, j] = norm_v
        if norm_v > tol:
            Q[:, j] = v / norm_v
        else:
            R[j, j] = 0.0
            Q[:, j] = 0.0

    return Q, R
