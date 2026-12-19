"""QR decomposition based on the (modified) Gram-Schmidt process."""
import numpy as np


def gram_schmidt(A):
    """Compute the reduced QR decomposition A = Q @ R.

    Q has orthonormal columns (m x n) and R is upper triangular (n x n).
    Requires linearly independent columns of A.
    """
    A = np.array(A, dtype=float, copy=True)
    if A.ndim != 2:
        raise ValueError("Gram-Schmidt requires a 2-D matrix.")
    m, n = A.shape
    if m < n:
        raise ValueError("Gram-Schmidt QR requires a matrix with rows >= columns.")

    tol = 1e-12
    Q = np.zeros((m, n))
    R = np.zeros((n, n))
    V = A.copy()

    for j in range(n):
        norm = np.linalg.norm(V[:, j])
        if norm <= tol:
            raise ValueError("Columns of the matrix are linearly dependent; "
                             "Gram-Schmidt cannot proceed.")
        R[j, j] = norm
        Q[:, j] = V[:, j] / norm
        for k in range(j + 1, n):
            R[j, k] = Q[:, j] @ V[:, k]
            V[:, k] -= R[j, k] * Q[:, j]
    return Q, R
