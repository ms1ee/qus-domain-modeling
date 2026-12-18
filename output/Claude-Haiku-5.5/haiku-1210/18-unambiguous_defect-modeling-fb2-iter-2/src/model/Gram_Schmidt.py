"""QR decomposition based on (modified) Gram-Schmidt orthogonalisation."""

import numpy as np


def gram_schmidt(A):
    """Return (Q, R) with A = Q @ R, Q having orthonormal columns.

    Requires A to have full column rank and rows >= columns.
    Q is m x n and R is n x n upper triangular.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a two-dimensional matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires rows >= columns")

    tol = 1e-12 * max(1.0, float(np.linalg.norm(A)))
    V = A.copy()
    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    for j in range(n):
        norm = float(np.linalg.norm(V[:, j]))
        if norm <= tol:
            raise ValueError("columns are linearly dependent; Gram-Schmidt cannot proceed")
        R[j, j] = norm
        Q[:, j] = V[:, j] / norm
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]
    return Q, R
