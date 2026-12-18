"""QR decomposition based on (modified) Gram-Schmidt orthogonalization."""

import numpy as np

_EPS = 1e-12


def gram_schmidt(A):
    """Compute A = Q @ R using modified Gram-Schmidt.

    A must have linearly independent columns (m >= n). Returns the reduced
    factors Q (m x n, orthonormal columns) and R (n x n, upper triangular).
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("input must be a 2-D matrix")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt requires a matrix with rows >= columns")

    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()
    for j in range(n):
        R[j, j] = np.linalg.norm(V[:, j])
        if R[j, j] < _EPS:
            raise ValueError("columns of A are linearly dependent")
        Q[:, j] = V[:, j] / R[j, j]
        for k in range(j + 1, n):
            R[j, k] = np.dot(Q[:, j], V[:, k])
            V[:, k] -= R[j, k] * Q[:, j]
    return Q, R
