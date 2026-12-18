"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition of an m x n matrix (m >= n).

    Returns (Q, R) with Q of shape m x n (orthonormal columns), R of shape
    n x n (upper triangular), and A = Q @ R.
    Raises ValueError if the columns of A are linearly dependent.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix.")
    m, n = A.shape
    if m == 0 or n == 0:
        raise ValueError("Gram-Schmidt requires a non-empty matrix.")
    if m < n:
        raise ValueError(f"Gram-Schmidt QR requires rows >= columns, got {m}x{n}.")

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()
    scale = max(1.0, float(np.max(np.abs(A))))
    tol = 1e-12 * scale

    for j in range(n):
        norm = np.linalg.norm(V[:, j])
        if norm <= tol:
            raise ValueError("Matrix columns are linearly dependent; QR decomposition is undefined.")
        R[j, j] = norm
        Q[:, j] = V[:, j] / norm
        if j + 1 < n:
            R[j, j + 1:] = Q[:, j] @ V[:, j + 1:]
            V[:, j + 1:] -= np.outer(Q[:, j], R[j, j + 1:])

    return Q, R
