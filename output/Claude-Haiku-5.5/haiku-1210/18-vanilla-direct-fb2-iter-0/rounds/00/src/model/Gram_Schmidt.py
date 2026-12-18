"""QR decomposition based on the (modified) Gram-Schmidt process."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition of A (m >= n) via Gram-Schmidt.

    Returns (Q, R) with A = Q @ R, Q of shape (m, n) having orthonormal
    columns and R upper triangular of shape (n, n).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix.")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires a matrix with rows >= columns.")

    Q = A.copy()
    R = np.zeros((n, n), dtype=float)
    tol = 1e-10 * max(1.0, float(np.linalg.norm(A)))

    for j in range(n):
        norm_j = float(np.linalg.norm(Q[:, j]))
        if norm_j <= tol:
            raise ValueError(
                "Gram-Schmidt failed: columns are linearly dependent "
                "(column {} is numerically zero after orthogonalization).".format(j + 1)
            )
        R[j, j] = norm_j
        Q[:, j] /= norm_j
        for k in range(j + 1, n):
            R[j, k] = float(np.dot(Q[:, j], Q[:, k]))
            Q[:, k] -= R[j, k] * Q[:, j]

    return Q, R
