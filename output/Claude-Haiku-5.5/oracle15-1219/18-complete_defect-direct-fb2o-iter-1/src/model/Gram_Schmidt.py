"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition using modified Gram-Schmidt.

    Args:
        A: numpy float array of shape (m, n) with m >= n and linearly
           independent columns.

    Returns:
        (Q, R) with Q of shape (m, n) having orthonormal columns, R upper
        triangular of shape (n, n), and A = Q @ R.

    Raises:
        ValueError: if A is not 2-D, has fewer rows than columns, or its
                    columns are linearly dependent.
    """
    A = np.asarray(A, dtype=float)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError(f"Gram-Schmidt requires rows >= columns, got shape {A.shape}")

    tol = max(m, n) * np.finfo(float).eps * max(1.0, float(np.max(np.abs(A))) if A.size else 1.0)

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()

    for j in range(n):
        norm_v = np.linalg.norm(V[:, j])
        if norm_v <= tol:
            raise ValueError("matrix columns are linearly dependent; QR (Gram-Schmidt) is not defined")
        R[j, j] = norm_v
        Q[:, j] = V[:, j] / norm_v
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]

    return Q, R
